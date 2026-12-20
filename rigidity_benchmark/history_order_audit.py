"""Check the gap between a workflow's origin and literal order tokens in its text.

Public reconstruction uses only released decisions. Optional archived histories
produce aggregate counts and never return strings, per-author results or IDs.
"""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import csv
import json
from hashlib import sha256
from pathlib import Path
import re

from .runner import load, save
from .split_release import PAIRS
from .selective_graph import METHODS

# Group the original decisions by common files and contract. v29 always
# supplies facts. Its old product may pass even after a nominal rule change.
SCHEMAS = {
    "release-v27-crossed": ("view", "source", "published_orders", ("block", "width", "target"),
                             ("none", "matched", "stale")),
    "release-v28-competing": ("view", "source", "published_orders", ("block", "width", "target"),
                              ("none", "matched", "east", "west", "both")),
    "release-v29-selective-reuse": ("arm", "owner", "submitted", ("owner", "width", "kind", "target"),
                                    ("facts", "note")),
    "release-v30-receipt-conflict": ("arm", "writer", "submitted", ("scene", "incumbent"),
                                     ("off", "aligned", "contrary")),
    "release-v31-receipt-visibility": ("arm", "writer", "submitted", ("scene", "direction", "display"),
                                       ("off", "current", "stale")),
    "release-v32-competing-visibility": ("arm", "writer", "submitted", ("scene", "direction", "display"),
                                        ("off", "current", "stale")),
}


def indicators(note, origin):
    """Contiguous ASCII word tokens, ignoring punctuation, case and spaces."""
    if type(note) is not str or not note.strip() or type(origin) is not int or origin not in range(4):
        raise ValueError("A saved workflow and a valid source order are required")
    tokens = re.findall("[a-z0-9_]+", note.casefold())
    pairs = set(zip(tokens, tokens[1:]))
    source = PAIRS[origin]
    command = any(m in METHODS and (a, b) == source for m, a, b in zip(tokens, tokens[1:], tokens[2:]))
    return dict(adjacent=source in pairs, method_adjacent=command,
                sufficient_tokens=not (Counter(source)-Counter(tokens)),
                competing_pair=any(p in pairs for p in PAIRS if p != source))


def _verified_json(path, digest):
    data = path.read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError("Input digest mismatch")
    return json.loads(data)


def _inputs(folder):
    record = load(folder/"reproduction.json")
    if record["status"] != "verified" or record["model_calls"]:
        raise ValueError("Missing independent public reproduction")
    plan = _verified_json(folder/"plan.json", record["inputs"]["plan.json"])
    acts = _verified_json(folder/"actions.json", record["inputs"]["actions.json"])
    study = plan["study"]
    if study not in SCHEMAS or acts["study"] != study:
        raise ValueError("Different cohort")
    table = folder/"analysis/decisions.csv"
    if sha256(table.read_bytes()).hexdigest() != record["outputs"]["analysis/decisions.csv"]:
        raise ValueError("Changed action data")
    with table.open(encoding="utf8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if len(rows) != len(acts["decisions"]) or len(rows) != len({r["slot"] for r in rows}):
        raise ValueError("Invalid decision count")
    return plan, acts, rows


def _authors(private, study, authors, expected):
    receipt = load(private/"verification.json")
    if receipt["status"] != "verified" or receipt["exit"]["exit_code"] != 0:
        raise ValueError("Unverified evidence")
    record = _verified_json(private/"report.json", receipt["original_report_sha256"])
    if record["study"] != study or len(record["histories"]) != len(authors):
        raise ValueError("Series mismatch")
    result = {}
    for person in record["histories"]:
        author, note = person["owner"], person["note"]
        if author not in authors or bool(note) != expected[author]["note"]:
            raise ValueError("Mismatched saved history")
        if note:
            result[author] = indicators(note, authors[author])
    if set(result) != {a for a in expected if expected[a]["note"]}:
        raise ValueError("Missing saved history")
    return result


def comparisons(plan, acts, rows):
    study = plan["study"]
    field, writer, submitted, keys, arms = SCHEMAS[study]
    control = arms[0]
    authors = {h["lesson"]["owner"]: PAIRS.index(tuple(h["lesson"]["orders"])) for h in plan["acquisition"]}
    eligibility = {e["owner"]: e for e in acts["enrolled"]}
    if set(authors) != set(eligibility):
        raise ValueError("Writer roster changed")
    groups = defaultdict(dict)
    for row in rows:
        group = groups[tuple(row[k] for k in keys)]
        if row[field] in group:
            raise ValueError("Repeated condition")
        valid = {int(row["target"]), int(row["target"]) ^ int(row.get("free", 0))}
        published = int(row[submitted]) if row[submitted] else None
        if (published in valid) != (row["delivered"] == "True"):
            raise ValueError("Mismatched delivery")
        group[row[field]] = (row, valid, published)

    comparisons = []
    for group in groups.values():
        if set(group) != set(arms):
            raise ValueError("Incomplete baseline match")
        base, valid, ref = group[control]
        for arm in arms[1:]:
            row, goal, final = group[arm]
            who = int(row[writer])
            if not eligibility[who]["staged"] or goal != valid or row["target"] != base["target"]:
                raise ValueError("Mismatched history or goal")
            source = authors[who]
            if control == "facts" and source != int(row["source"]):
                raise ValueError("Wrong factual baseline")
            if "display" in row:
                condition = arm+"_"+row["display"]
            elif control == "facts":
                condition = row["kind"]
            else:
                condition = arm
            old = final == source
            direct = row.get("route") == "direct"
            old_ref = ref == source
            direct_ref = base.get("route") == "direct"
            comparisons.append((condition, who, dict(
                comparisons=True, origin_invalid=source not in valid,
                control_delivered=ref in valid, note_delivered=final in valid,
                gains=ref not in valid and final in valid, losses=ref in valid and final not in valid,
                control_rebuilt_origin=old_ref and not direct_ref, control_direct_origin=old_ref and direct_ref,
                rebuilt_origin=old and not direct, direct_origin=old and direct,
                rebuilt_origin_rejected=old and not direct and source not in valid,
                loss_rebuilt_origin=old and not direct and source not in valid and ref in valid)))
    return authors, eligibility, comparisons


def tally(comparisons, features=None):
    by_arm, identities = defaultdict(Counter), defaultdict(set)
    for condition, writer, indicators_row in comparisons:
        by_arm[condition].update(indicators_row)
        identities[condition].add(writer)
        if features is not None:
            f = features[writer]
            for event in ("rebuilt_origin_rejected", "loss_rebuilt_origin"):
                by_arm[condition].update({event+"_without_"+k: int(indicators_row[event] and not f[k]) for k in
                                         ("adjacent", "sufficient_tokens", "method_adjacent")})
    for condition, ids in identities.items():
        counter = by_arm[condition]
        n = counter["comparisons"]
        if counter["note_delivered"]-counter["control_delivered"] != counter["gains"]-counter["losses"]:
            raise ValueError("Unbalanced deliveries")
        if counter["loss_rebuilt_origin"] > counter["losses"] or counter["origin_invalid"] not in (0, n):
            raise ValueError("Ambiguous applicability")
        counter["authors"] = len(ids)
    return dict(by_arm)


def audit(folder, private=None):
    plan, acts, rows = _inputs(folder)
    study = plan["study"]
    authors, eligibility, matches = comparisons(plan, acts, rows)
    used = {i for _, i, _ in matches}
    result = dict(study=study, decisions=len(rows), written=sum(r["note"] for r in eligibility.values()),
                  used=len(used), public=tally(matches), model_calls=0)
    if private is not None:
        features = _authors(private, study, authors, eligibility)
        result.update(used_notes={key: sum(features[i][key] for i in used) for key in
                                  ("adjacent", "method_adjacent", "sufficient_tokens", "competing_pair")},
                      augmented=tally(matches, features))
    return result


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--private-archive", type=Path)
    args = parser.parse_args()
    save(args.output, audit(args.folder, args.private_archive))
