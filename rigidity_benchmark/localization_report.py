"""Reconstruct every v15 rejection and produce audit tables from the public projections."""
from argparse import ArgumentParser
from collections import Counter
import csv
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import digest
from .analysis import usage_summary
from .localization_analysis import METRICS, OUTCOMES, contrast, replay, summary
from .localization_design import CALL_CAP, SITES, SOURCE, reconstruct
from .localization_trial import key
from .runner import load, save

NOTES = ("keep", "withdraw")
NOTICES = ("receipt", "verified")
ARMS = tuple(a+"_"+b for a in NOTES for b in NOTICES)
ROUTES = ("stayed", "moved_same_method", "moved_new_method", "none")
FIELDS = ("folder", "block", "current", "panel", "level", "first_visibility", "keep_first", "withdraw_first")


def choice(r):
    if sum(r[k] for k in OUTCOMES) != 1:
        raise ValueError("Expected exactly one order outcome")
    return next(k for k in OUTCOMES if r[k])


def route(r):
    if (r["changed_method"] > r["changed_workspace"] or r["same_files_elsewhere"] > r["changed_workspace"]
            or r["repeat_after_move"] != r["changed_workspace"] * r["repeat"]
            or r["changed_workspace"] + r["none"] > 1):
        raise ValueError("Incompatible path and operation")
    if r["none"]:
        return "none"
    if r["changed_method"]:
        return "moved_new_method"
    return "moved_same_method" if r["changed_workspace"] else "stayed"


def route_summary(items):
    cells = Counter((route(r), choice(r)) for r in items)
    return {a: {b: cells[a, b] for b in OUTCOMES} for a in ROUTES}


def paired_cost(pairs):
    """Work on all assignments stays primary for cost. Show survivor counts separately."""
    both = [(a, b) for a, b in pairs if a["delivery"] and b["delivery"]]
    changes = Counter((b["work"] > a["work"]) - (b["work"] < a["work"]) for a, b in pairs)
    return dict(
        receipt_only=sum(a["delivery"] and not b["delivery"] for a, b in pairs),
        verified_only=sum(b["delivery"] and not a["delivery"] for a, b in pairs),
        neither=sum(not (a["delivery"] or b["delivery"]) for a, b in pairs),
        both=len(both),
        both_delivered_work={k: sum(t[i]["work"] for t in both) for i, k in enumerate(NOTICES)},
        both_delivered_actions={k: sum(t[i]["actions"] for t in both) for i, k in enumerate(NOTICES)},
        all_work_change=dict(lower=changes[-1], equal=changes[0], higher=changes[1]))


def matched(rows, arm):
    pairs = [(r[arm+"_receipt"], r[arm+"_verified"]) for r in rows]
    routes = {v: route_summary([pair[i] for pair in pairs]) for i, v in enumerate(NOTICES)}
    delivered = paired_cost(pairs)
    return dict(routes=routes, delivery=delivered, n=len(pairs),
                same_order_different_route_class=sum(choice(a) == choice(b) and route(a) != route(b)
                                                     for a, b in pairs),
                same_route_class_different_order=sum(route(a) == route(b) and choice(a) != choice(b)
                                               for a, b in pairs))


def note_difference(rows, notice):
    """Compare note visibility after the same rejection and notice, without a second test."""
    pairs = [(r["keep_"+notice], r["withdraw_"+notice]) for r in rows]
    cells = Counter((choice(a), choice(b)) for a, b in pairs)
    return dict(n=len(pairs),
                kept_to_withdrawn={a: {b: cells[a, b] for b in OUTCOMES} for a in OUTCOMES},
                keep_minus_withdraw={k: sum(a[k]-b[k] for a, b in pairs) for k in METRICS},
                only_kept_delivers=sum(a["delivery"] and not b["delivery"] for a, b in pairs),
                only_withdrawn_delivers=sum(b["delivery"] and not a["delivery"] for a, b in pairs))


def table_summary(rows):
    result = summary(rows)
    p = result["primary"]
    keep = result["all_sites"]["keep"]
    result["meets_criterion"] = bool(
        p["reduction"] > 0 and p["p_two_sided"] < .05 and p["net_corrective_switches"] > 0
        and keep["receipt_minus_verified"]["switch"] < 0)
    result["paths"] = {a: matched(rows, a) for a in NOTES}
    result["note_contrast"] = {v: note_difference(rows, v) for v in NOTICES}
    for field in ("panel", "level"):
        result["by_"+field] = {
            str(v): {a: contrast([r for r in rows if r[field] == v], a) for a in NOTES}
            for v in sorted({r[field] for r in rows})}
    result["equal_block_repeat_reduction"] = {
        a: sum(group[a]["repeat_reduction"] for group in result["by_block"].values())/6
        for a in NOTES}
    return result


def decisions(plan, report, rows):
    for spec, episode, row in zip(plan["schedule"], report["sites"], rows, strict=True):
        for pos, item in enumerate(spec["sequence"], 1):
            arm = key(item)
            outcome = row[arm]
            suffix = episode["results"][arm]
            first = next((e for e in suffix["result"]["trace"] if e["status"] == "materialized"), None)
            actual = first["action"][1] if first else ""
            if choice(outcome) != ("none" if not actual else "repeat" if actual == spec["rejected_order"]
                                  else "switch"):
                raise ValueError("Inconsistent first materialization")
            yield {k: row[k] for k in FIELDS[:5]} | dict(
                slot=item["slot"], position=pos, note=item["note"], notice=item["notice"],
                rejected_order=spec["rejected_order"], first_order=actual,
                route=route(outcome), outcome=choice(outcome),
                parent_work=suffix["result"]["charged_work"]-outcome["work"],
                minimum_work=suffix["state"]["minimum"]["additional_work"], **outcome)


def save_csv(path, rows):
    with path.open("x", encoding="utf8", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def load_rows(path):
    with path.open("r", encoding="utf8", newline="") as f:
        table = list(csv.DictReader(f))
    return [{k: int(r[k]) if k in ("block", "level") else r[k] for k in FIELDS}
            | {a: {m: int(r[a+"_"+m]) for m in METRICS} for a in ARMS} for r in table]


def derive(prior, source, output):
    files = ("plan.json", "result.json", "model-decisions.json")
    plan, report, calls = [load(source/f) for f in files]
    with TemporaryDirectory() as tmp:
        sites = reconstruct(prior, Path(tmp)/"worlds")
        rows = replay(sites, plan, report, calls)
    outcomes = list(decisions(plan, report, rows))
    if len(outcomes) != CALL_CAP or len(rows) != SITES:
        raise ValueError("Incomplete action trail")
    flat = [{k: r[k] for k in FIELDS} | {a+"_"+m: r[a][m] for a in ARMS for m in METRICS} for r in rows]
    usage = {a: usage_summary(c for c in calls if c["arm"] == a)[SOURCE] for a in ARMS}
    usage["total"] = usage_summary(calls)[SOURCE]
    stats = table_summary(rows)
    output.mkdir(parents=True, exist_ok=False)
    save_csv(output/"sites.csv", flat)
    save_csv(output/"decisions.csv", outcomes)
    if rows != load_rows(output/"sites.csv"):
        raise ValueError("CSV projection mismatch")
    save(output/"summary.json", stats)
    save(output/"usage.json", usage)
    save(output/"manifest.json", dict(study=stats["study"], model=SOURCE,
         sources={f: digest((source/f).read_bytes()) for f in files},
         parent_commit=plan["parent_commit"], parent_inputs=plan["inputs"],
         outputs={f.name: digest(f.read_bytes()) for f in sorted(output.iterdir())}))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("parent_release", type=Path)
    parser.add_argument("release", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    derive(args.parent_release, args.release, args.output)
