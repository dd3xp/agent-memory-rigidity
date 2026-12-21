"""Rebuild 128 decisions using only bounded actions, costs and the preregistered plan."""
from argparse import ArgumentParser
from collections import defaultdict
import csv
from pathlib import Path

from research.build_reuse import canonical, digest
from .analysis import usage_summary
from .bound41_design import ATTEMPT_CAP, CAP, SOURCE, STUDY, allowed_slots
from .bound41_score import summarize
from .bound41_measures import aggregate
from .diversity_state import sites
from .incumbent_public import check_ledger
from .rebuild_state import EmptyGraph, redact
from .runner import load, save
from .split_release import PAIRS


def project(plan, report, audit):
    """Permit only enumerated commands and numeric counts, never the writer text."""
    allowed = allowed_slots(plan)
    decisions = [dict(slot=r["slot"], terminal=r["outcome"]["terminal"], commands=redact(r["commands"]))
                 for r in report["rows"]]
    data = dict(study=STUDY, decisions=decisions)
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


def restore(plan, public, ledger):
    allowed = allowed_slots(plan)
    if (set(public) != {"study", "decisions"} or public["study"] != STUDY
            or len(ledger) != CAP):
        raise ValueError("Missing or extraneous inputs")
    if list(allowed) != [c["slot"] for c in ledger]:
        raise ValueError("Out-of-order decisions")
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
    stats = summarize(plan, dict(study=STUDY, rows=records))
    return records, stats


def costs(plan, ledger):
    slots = allowed_slots(plan)
    groups = defaultdict(list)
    for item in ledger:
        groups["all"].append(item)
        spec = slots[item["slot"]]
        groups[spec["arm"]].append(item)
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
    save(output/"scores.json", stats)
    save(output/"strata.json", aggregate(stats))
    save(output/"costs.json", costs(plan, ledger))
    save(output/"paths.json", {r["slot"]: r["outcome"] for r in rows})
    details = []
    for scene in stats["scenes"]:
        for position, (arm, cell) in enumerate(scene["arms"].items(), 1):
            site, first, method = cell["route"] or (None, None, None)
            details.append(dict(slot=cell["slot"], panel=scene["block"], window=scene["window"],
                                scene=scene["scene"], target=scene["target"], width=scene["width"],
                                position=position, arm=arm, writer=cell["writer"], terminal=cell["terminal"],
                                workspace=site, first_file=first, method=method, product=cell["absolute"],
                                submitted=int(cell["submitted"]), correct=int(cell["delivered"]),
                                outcome=cell["product"], catalog_work=768, additional_work=cell["work"]))
    with (output/"decisions.csv").open("x", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(details[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(details)
    return dict(paths=len(details), reproduced_sha256=digest(canonical(rows)), **stats["registered"])


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(derive(args.source, args.output))
