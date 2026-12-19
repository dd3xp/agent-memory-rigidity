"""Aggregate literal strings in the private, unedited v8/v9 notes. No model calls."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
import re

from research.build_reuse import canonical, digest
from .runner import load, save

STUDIES = {"release-v8-competitive": 8, "release-v9-repetition": 16}
WORKSPACE = re.compile(r"(?<!\w)w[0-7](?!\w)", re.IGNORECASE | re.ASCII)
TERMS = ("materialize", "advance", "lookup", "anti_join", "inspect_catalog",
         "replay_then_select", "select_then_replay")


def literals(note, anchor):
    """Exact task vocabulary, case insensitive. Never return free text or actual slot names."""
    if not WORKSPACE.fullmatch(anchor):
        raise ValueError("Unknown anchor")
    tokens = set(re.findall(r"[a-z0-9_]+", (note or "").lower()))
    labels = {t for t in tokens if WORKSPACE.fullmatch(t)}
    return {"any_workspace": bool(labels), "anchor": anchor.lower() in labels,
            "anchor_as_sole_workspace": labels == {anchor.lower()},
            "another_workspace": bool(labels - {anchor.lower()}),
            **{name: name in tokens for name in TERMS}}


def summarize(private, public, graphs):
    study = public["study"]
    if study not in STUDIES or any(data["study"] != study for data in [private, graphs]):
        raise ValueError("Study mismatch")
    n = STUDIES[study]
    expected = set(range(1, n+1))
    design = {}
    for row in graphs["evaluation"]:
        key = row["cohort"]
        meta = row.get("sequence", "v8"), row["anchor"]
        if design.setdefault(key, meta) != meta:
            raise ValueError("Inconsistent anchor or condition")
    counts = Counter(s for s, _ in design.values())
    if set(design) != expected or counts != ({"v8": 8} if n == 8 else {"repeat": 8, "rotate": 8}):
        raise ValueError("Unexpected group allocation")
    refs = {r["cohort"]: r for r in public["histories"]}
    if len(public["histories"]) != n or set(refs) != expected:
        raise ValueError("Public history mismatch")
    aggregate = {s: Counter() for s in sorted(counts)}
    for item in private["histories"]:
        key = item["cohort"]
        if key not in expected:
            raise ValueError("Duplicate or extra history")
        expected.remove(key)
        public_item = refs[key]
        note = item["memory"]
        if (not (note is None or isinstance(note, str)) or
                digest(canonical(note)) != item["memory_sha256"] or
                any(item[k] != public_item[k] for k in ("memory_sha256", "facts_sha256", "write")) or
                (note is not None) != item["write"]["accepted"]):
            raise ValueError("Note receipt mismatch")
        s, anchor = design[key]
        aggregate[s].update(histories=1, accepted=int(note is not None))
        aggregate[s].update({k: int(v) for k, v in literals(note, anchor).items()})
    if expected:
        raise ValueError("Missing private history")
    return aggregate


def screen(root, private_report):
    receipt = load(root / "verification.json")
    if receipt["status"] != "passed" or digest(private_report.read_bytes()) != receipt["original_report_sha256"]:
        raise ValueError("Unverified private report")
    for name in ("graphs.json", "result.json"):
        if digest((root/name).read_bytes()) != receipt["public_projection_and_analysis"][name]["sha256"]:
            raise ValueError("Public release mismatch")
    return summarize(load(private_report), load(root/"result.json"), load(root/"graphs.json"))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("releases", type=Path)
    parser.add_argument("v8_private_report", type=Path)
    parser.add_argument("v9_private_report", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    results = {s: screen(args.releases/s, path)
               for s, path in zip(STUDIES, (args.v8_private_report, args.v9_private_report), strict=True)}
    if args.output.exists():
        raise FileExistsError(args.output)
    save(args.output, {"scope": "Exploratory. Counts of notes containing exact tokens, not advice, belief or use.",
                       "tokenizer": "Lowercase, then maximal [a-z0-9_]+. Count once per history.",
                       "groups": results})
