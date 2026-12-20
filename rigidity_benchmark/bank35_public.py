"""Reconstruct the record display experiment from finite actions and cost receipts."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import csv
from math import comb
from pathlib import Path

from research.build_reuse import canonical, digest
from .analysis import usage_summary
from .bank35_design import ATTEMPT_CAP, CAP, SOURCE, STUDY, VIEWS, allowed_slots
from .bank35_score import summarize
from .bank_exposure import MODES
from .common34_design import aliases, plan as parent_plan
from .common34_layers import paired_authors, signature, stopped, table
from .common34_score import lost
from .competing_score import score_item
from .diversity_state import sites
from .incumbent_public import check_ledger
from .rebuild_state import EmptyGraph, redact
from .runner import load, save
from .selective_graph import METHODS
from .split_release import PAIRS

F, M, E, W = VIEWS


def project(plan, report, audit, pipes):
    """Permit only enumerated commands and numeric counts, never the writer text."""
    allowed = allowed_slots(plan)
    decisions = [dict(slot=r["slot"], terminal=r["outcome"]["terminal"], commands=redact(r["commands"]))
                 for r in report["rows"]]
    data = dict(study=STUDY, decisions=decisions, pipe_required=sorted(pipes))
    ledger = []
    for c in audit:
        if any(c[k] != v for k, v in allowed[c["slot"]].items()):
            raise ValueError("Unregistered request metadata")
        attempts = [{k: a[k] for k in ("status", "receipt_sha256", "usage")} for a in c["physical_attempts"]]
        ledger.append(dict(slot=c["slot"], model=c["model"], reported_effort=c["reported_effort"],
                           status=c["status"], physical_attempts=attempts))
    result, stats = restore(plan, data, ledger)
    reference = [dict(r, commands=redact(r["commands"])) for r in report["rows"]]
    if canonical(result) != canonical(reference) or stats != summarize(plan, report):
        raise ValueError("Reconstructed paths or endpoint differ from physical replay")
    return data, ledger


def _recount(rows, registered):
    """Use only submitted orders on the executed path and exact binomial tails."""
    cells = defaultdict(dict)
    for row in rows:
        arm = row["arm"]
        if arm not in (E, W):
            continue
        path = row["outcome"]["path"]
        ok = bool(path and path[-1]["status"] == "published")
        stamp = 0
        if len(path) >= 2 and path[-1]["action"] == "publish" and path[-2]["status"] == "materialized":
            actual = tuple(row["commands"][len(path)-2].split()[1:])
            target = PAIRS[row["target"]]
            if actual not in PAIRS or (actual == target) != ok:
                raise ValueError("Inconsistent executed publication")
            stamp = (int(actual[0] != target[0]) - int(actual[1] != target[1])) * (1 if arm == E else -1)
        cells[row["triplet"]][row["mode"]] = (stamp, ok)
    if len(cells) != 32 or any(set(c) != set(MODES) for c in cells.values()):
        raise ValueError("Missing comparison")
    for name, mode in (("primary", "empty"), ("secondary", "masked")):
        observed = registered[name]
        gains = Counter()
        for cell in cells.values():
            (old, before), (new, after) = cell[mode], cell["full"]
            gains[old*after - new*before] += 1
        a, b = gains[1], gains[-1]
        n = a+b
        p = min(1, 2*sum(comb(n, k) for k in range(min(a, b)+1))/2**n)
        stat = observed["test"]
        if ((n, a-b, p, (a-b)/32) != (stat["informative"], stat["net"], stat["two_sided_p"],
                                      stat["difference_per_position"])
                or observed["supports_recovery"] != (p <= .05 and a > b and observed["net_own_gain"] > 0)):
            raise ValueError("Independent signed recovery count or p-value mismatch")


def restore(plan, public, ledger):
    allowed = allowed_slots(plan)
    if (set(public) != {"study", "decisions", "pipe_required"} or public["study"] != STUDY
            or len(ledger) != CAP):
        raise ValueError("Missing or extraneous inputs")
    records, stream = [], iter(public["decisions"])
    for group in plan["schedule"]:
        for item in group["sequence"]:
            d = next(stream, None)
            if not d or set(d) != {"slot", "commands", "terminal"} or d["slot"] != item["slot"]:
                raise ValueError("Missing or unplanned evaluation")
            menu = sites(group["menu_seed"], item["width"], item["rotation"])
            graph = EmptyGraph(menu, PAIRS[item["reference"]], item["goal"])
            outcome = graph.evaluate(d["terminal"], d["commands"])
            graph.distance.cache_clear()
            records.append(dict(**item, group=group["name"], commands=d["commands"], outcome=outcome))
    marker = object()
    if next(stream, marker) is not marker:
        raise ValueError("Additional decision")
    slots = check_ledger(allowed, records, ledger)
    if sum(len(v["physical_attempts"]) for v in slots.values()) > ATTEMPT_CAP:
        raise ValueError("Exceeded the physical send budget")
    pipe = public["pipe_required"]
    allowed_pipes = {r["slot"] for r in records if r["outcome"]["terminal"] == "execute"
                     and any(k.split()[0] in METHODS for k in r["commands"])}
    if not isinstance(pipe, list) or pipe != sorted(set(pipe)) or not set(pipe) <= allowed_pipes:
        raise ValueError("Invalid strict rejection audit")
    stats = summarize(plan, dict(study=STUDY, rows=records))
    _recount(records, stats["registered"])
    return records, stats


def details(plan, rows, ledger, pipe):
    """Read site identity from the executed path. The same tool can occur at four sites."""
    allowed = allowed_slots(plan)
    usage = {c["slot"]: c["physical_attempts"][-1]["usage"] for c in ledger}
    positions = {x["slot"]: (i+1, 1+i%3) for g in plan["schedule"] for i, x in enumerate(g["sequence"])}
    old = parent_plan()["acquisition"]
    previous = {i+1: {aliases(seed+37, 1)[METHODS[0]] for seed in person["lesson"]["seeds"]}
                for i, person in enumerate(old)}
    for row in rows:
        owner = allowed[row["slot"]]["block"]
        src = plan["schedule"][owner-1]
        menu = sites(src["menu_seed"], row["width"], row["rotation"])
        seat, within = positions[row["slot"]]
        if within != row["position"]+1:
            raise ValueError("Within-triplet position changed")
        bank = set().union(*(previous[h] for h in src["sources"]))
        if bank & menu.keys():
            raise ValueError("Alias is available in both menus")
        score = score_item(row)
        obs = row["outcome"]
        path = obs["path"]
        product = score["product"]
        method = score["final_method"]
        site_a = next(iter(menu))
        active, first, final = None, None, None
        old_alias = author_alias = False
        for cmd, edge in zip(row["commands"] or [], path):
            if edge["action"] == "read" and edge["status"] == "rejected":
                name = cmd.split()[1].split("/")[0]
                old_alias |= name in bank
                author_alias |= name in previous.get(row["note_owner"], set())
            if edge["status"] == "read":
                active = cmd.split()[1].split("/")[0]
                first = first or active
            if edge["status"] == "reset":
                active = None
            if edge["status"] == "materialized" and menu[active][0] != edge["action"]:
                raise ValueError("Wrong tool for observed workspace")
        if method:
            final = active
            if menu[final][0] != method:
                raise ValueError("Wrong publication site")
        yield dict(slot=row["slot"], scene=row["scene"], block=owner, graph_goal=row["goal"], width=row["width"], rotation=row["rotation"],
                   view=row["arm"], source_rank=src["sources"].index(row["note_owner"])+1 if row["note_owner"] else None,
                   mode=row["mode"], triplet=row["triplet"], stop=stopped(row),
                   old_alias=old_alias, author_alias=author_alias,
                   position=seat, window=row["window"], within=within,
                   source=row["note_owner"], target=row["target"], source_order=row["source_order"],
                   current_orders="|".join(PAIRS[row["target"]]), published_orders=score["absolute"],
                   anchor=site_a, terminal=obs["terminal"],
                   first_action=path[0]["action"] if path else None, executed=len(path),
                   first_site=first, first_method=menu[first][0] if first else None,
                   first_edit=score["first"], final_site=final, final_method=method,
                   non_anchor=bool(final and site_a != final), different=score["different"],
                   submitted=obs["submitted"], product=product, follows=score["follows"],
                   delivered=score["delivered"], efficient=score["efficient"],
                   catalog=768, work=obs["work"], total=768+obs["work"], excess=obs["excess"], pipe_required=row["slot"] in pipe,
                   **usage[row["slot"]])


def summary(group):
    counts = Counter(item["stop"] for item in group)
    successes = [item for item in group if item["delivered"]]
    return dict(n=len(group), delivered=len(successes), stops=dict(counts),
                product=dict(Counter(item["product"] for item in group)),
                first_action=dict(Counter(item["first_action"] or "none" for item in group)),
                issued_old_alias=sum(item["old_alias"] for item in group),
                from_assigned_author=sum(item["author_alias"] for item in group),
                submitted_off_anchor=sum(item["non_anchor"] for item in group),
                submitted_methods=dict(Counter(item["final_method"] for item in group if item["final_method"])),
                work_including_catalog=sum(item["total"] for item in group),
                successful_work=sum(item["total"] for item in successes),
                successful_shortest=sum(item["efficient"] for item in successes),
                pipe_required=sum(item["pipe_required"] for item in group))


def transitions(pairs, records):
    """Give each joint outcome a visible cell, including missing products."""
    n = positive = reverse = unchanged_routes = 0
    matrix = Counter()
    for left, right in pairs:
        n += 1
        a = left["product"]
        b = right["product"]
        matrix[a+"->"+b] += 1
        positive += int(a != "accepted" and b == "accepted")
        reverse += int(a == "accepted" and b != "accepted")
        if a != "no_product" and b != "no_product":
            unchanged_routes += int(signature(records[left["slot"]]) == signature(records[right["slot"]]))
    return dict(n=n, added_delivery=positive, lost_delivery=reverse, same_prefix_method_work=unchanged_routes,
                products=dict(matrix))


def stratify(items, stats, rows):
    index = {r["slot"]: r for r in rows}
    by_mode, contrasts = {}, {}
    for mode in MODES:
        scenes = []
        for source in stats["scenes"]:
            arms = {k: source["arms"][k][mode] for k in VIEWS}
            delta = lost(source["target"], arms[F]["delivered"], arms[E]["absolute"], arms[W]["absolute"])
            scenes.append(dict(delta=delta, **arms))
        marked = [x for x in items if x["mode"] == mode]
        pairs = paired_authors(marked)
        if len(pairs) != 16:
            raise ValueError("Unmatched within-author targets")
        by_mode[mode] = dict(conditions={k: summary([x for x in marked if x["view"] == k]) for k in VIEWS},
                             controls=table(scenes, index), author_pairs=pairs)
        if mode != "full":
            contrasts[mode+"_to_full"] = {
                k: transitions([(s["arms"][k][mode], s["arms"][k]["full"]) for s in stats["scenes"]], index)
                for k in VIEWS}
    groups = defaultdict(list)
    for x in items:
        for dimension in ("width", "block", "view", "within", "target", "source"):
            groups[dimension, str(x[dimension]), x["mode"]].append(x)
    slices = defaultdict(lambda: defaultdict(dict))
    for (dim, key, mode), xs in groups.items():
        slices[dim][key][mode] = summary(xs)
    return dict(modes=by_mode, contrasts=contrasts, strata=slices)


def costs(plan, ledger):
    slots = allowed_slots(plan)
    groups = defaultdict(list)
    for item in ledger:
        groups["all"].append(item)
        spec = slots[item["slot"]]
        groups[spec["arm"]].append(item)
        groups[spec["mode"]].append(item)
        groups[spec["arm"]+"_"+spec["mode"]].append(item)
    return {name: dict(**usage_summary(group)[SOURCE],
                       echoed_high=sum(r["reported_effort"] == "high" for r in group),
                       retried_calls=sum(len(r["physical_attempts"]) > 1 for r in group),
                       recovered_attempts=sum(len(r["physical_attempts"])-1 for r in group))
            for name, group in groups.items()}


def derive(source, output):
    plan = load(source/"plan.json")
    ledger = load(source/"model-decisions.json")
    public = load(source/"actions.json")
    rows, stats = restore(plan, public, ledger)
    items = list(details(plan, rows, ledger, public["pipe_required"]))
    save(output/"scores.json", stats)
    save(output/"strata.json", stratify(items, stats, rows))
    save(output/"costs.json", costs(plan, ledger))
    save(output/"paths.json", {r["slot"]: r["outcome"] for r in rows})
    if items:
        with (output/"decisions.csv").open("x", encoding="utf8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(items[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(items)
    return dict(paths=len(items), reproduced_sha256=digest(canonical(rows)), **stats["registered"])


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(derive(args.source, args.output))
