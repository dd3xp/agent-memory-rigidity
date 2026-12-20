"""Rebuild the paired factual comparison using finite actions only."""
from argparse import ArgumentParser
from collections import defaultdict
import csv
from math import comb
from pathlib import Path

from research.build_reuse import canonical, digest
from .analysis import usage_summary
from .diversity_state import sites
from .incumbent_public import check_ledger
from .compvis32_score import cohort, score_item
from .compvis32_repairs import verify
from .facts33_design import ATTEMPT_CAP, SOURCE, STUDY, allowed_slots
from .facts33_score import summarize
from .facts33_effects import tabulate
from .split_release import PAIRS
from .split_control import edit_mask
from .runner import load, save
from .selective_graph import Graph, METHODS, redact


def project(plan, report, audit, aliases):
    """Permit only enumerated commands and numeric counts, never the writer text."""
    allowed = allowed_slots(plan)
    enrolled = [{k: r[k] for k in ("owner", "deliveries", "note", "staged")}
                for r in report["enrollment"]["rows"]]
    decisions = [dict(slot=r["slot"], terminal=r["outcome"]["terminal"], commands=redact(r["commands"]))
                 for r in report["rows"]]
    data = dict(study=STUDY, enrolled=enrolled,
                decisions=decisions, pipe_required=sorted(aliases))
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
    """Recount from the last executed operation and actual publication only."""
    by_pair = defaultdict(dict)
    for r in rows:
        if r["arm"] != "stale":
            continue
        rebuilt = None
        for cmd, step in zip(r["commands"] or [], r["outcome"]["path"]):
            if step["status"] in ("read", "reset"):
                rebuilt = None
            elif step["status"] == "materialized":
                rebuilt = PAIRS.index(tuple(cmd.split()[1:]))
        path = r["outcome"]["path"]
        published = bool(path and path[-1]["action"] == "publish")
        by_pair[r["pair"]][r["augmented"]] = int(published and rebuilt == (r["incumbent"] ^ 3))
    diffs = [v[True]-v[False] for v in by_pair.values()]
    n = sum(map(abs, diffs))
    tail = sum(comb(n, i) for i in range(n+1) if abs(2*i-n) >= abs(sum(diffs)))
    if (len(diffs) != 32 or diffs.count(1) != registered["note_only_j"]
            or diffs.count(-1) != registered["facts_only_j"] or tail / (1 << n) != registered["two_sided_p"]):
        raise ValueError("Independent publication or sign count failed")


def restore(plan, public, ledger):
    allowed = allowed_slots(plan)
    if (set(public) != {"study", "enrolled", "decisions", "pipe_required"} or public["study"] != STUDY
            or any(set(r) != {"owner", "deliveries", "note", "staged"} for r in public["enrolled"])):
        raise ValueError("Foreign data or extra input field")
    enrolled = public["enrolled"]
    owners = cohort(plan, enrolled)
    records, stream = [], iter(public["decisions"])
    for group in plan["schedule"]:
        if group["owner"] not in owners:
            continue
        for item in group["sequence"]:
            d = next(stream, None)
            if not d or set(d) != {"slot", "commands", "terminal"} or d["slot"] != item["slot"]:
                raise ValueError("Missing or unplanned evaluation")
            menu = sites(item["menu_seed"], item["width"], item["rotation"])
            old = PAIRS[item["incumbent"]]
            graph = Graph(menu, old, edit_mask(old, PAIRS[item["target"]]))
            outcome = graph.evaluate(d["terminal"], d["commands"])
            if redact(d["commands"]) != d["commands"]:
                raise ValueError("Unredacted command")
            graph.distance.cache_clear()
            records.append(dict(**item, group=group["name"], commands=d["commands"], outcome=outcome))
    marker = object()
    if next(stream, marker) is not marker:
        raise ValueError("Additional decision")
    slots = check_ledger(allowed, records, ledger)
    if sum(len(v["physical_attempts"]) for v in slots.values()) > ATTEMPT_CAP:
        raise ValueError("Exceeded the physical send budget")
    if list(slots) != list(allowed):
        raise ValueError("Wrong order or incomplete ledger")
    pipe = public["pipe_required"]
    allowed_pipes = {r["slot"] for r in records if r["outcome"]["terminal"] == "execute"
                     and any(k.split()[0] in METHODS for k in r["commands"])}
    if not isinstance(pipe, list) or pipe != sorted(set(pipe)) or not set(pipe) <= allowed_pipes:
        raise ValueError("Invalid strict rejection audit")
    enrollment = dict(blocks=owners, rows=enrolled, counts=dict(eligible=len(owners)))
    stats = summarize(plan, dict(study=STUDY, enrollment=enrollment, rows=records))
    _recount(records, stats["registered"])
    return records, stats


def details(plan, rows, ledger, pipe):
    """Keep the actual operation, accepted output and cost distinct."""
    allowed = allowed_slots(plan)
    usage = {c["slot"]: c["physical_attempts"][-1]["usage"] for c in ledger}
    positions = {x["slot"]: i+1 for g in plan["schedule"] for i, x in enumerate(g["sequence"])}
    for row in rows:
        owner = allowed[row["slot"]]["block"]
        src = plan["schedule"][owner-1]
        menu = sites(row["menu_seed"], row["width"], row["rotation"])
        score = score_item(src, row)
        obs = row["outcome"]
        path = obs["path"]
        active, first, final, product = None, None, None, row["incumbent"]
        for cmd, edge in zip(row["commands"] or [], path):
            if edge["status"] == "read":
                active = cmd.split()[1].split("/")[0]
                first = first or active
                product, final = None, None
            if edge["status"] == "reset":
                active, product, final = None, None, None
            if edge["status"] == "materialized":
                if menu[active][0] != edge["action"]:
                    raise ValueError("Wrong tool for observed workspace")
                final = active
                product = PAIRS.index(tuple(cmd.split()[1:]))
        publication = bool(path and path[-1]["action"] == "publish")
        submitted = score["submitted"]
        if (product if publication else None) != submitted:
            raise ValueError("Published recipe does not match executed parameters")
        diff = row["incumbent"] ^ row["target"]
        loss_edge = next((e["action"] for e in path if e["remaining"] is None or e["loss"]), None)
        yield dict(slot=row["slot"], panel=owner, width=row["width"], rotation=row["rotation"],
                   arm=row["arm"], position=row["position"], window=row["window"], scene=row["scene"],
                   period=row["period"], pair=row["pair"], offset=row["offset"],
                   direction=row["side"], visible=row["visible"],
                   display="plus" if row["augmented"] else "facts", writer=row["writer"], sequence=positions[row["slot"]],
                   incumbent=row["incumbent"], target=row["target"], competitor=row["incumbent"] ^ 3,
                   side=("none", "west", "east", "both")[diff],
                   check="verified" if obs["minimum"] == 0 else "mismatch", terminal=obs["terminal"],
                   first_action=path[0]["action"] if path else None, executed=len(path),
                   first_site=first, first_method=menu[first][0] if first else None,
                   last_site=final, last_method=menu[final][0] if final else None,
                   publication=publication, submitted=submitted, route=score["route"],
                   explicit_target=submitted == row["target"],
                   rejected=bool(path and path[-1]["status"] == "rejected"), first_loss=loss_edge,
                   delivered=score["delivered"], efficient=score["efficient"],
                   sunk=13056, minimum=obs["minimum"], work=obs["work"], total=13056+obs["work"],
                   excess=obs["excess"], pipe_required=row["slot"] in pipe, **usage[row["slot"]])


def costs(plan, ledger):
    slots = allowed_slots(plan)
    groups = defaultdict(list)
    for item in ledger:
        groups["all"].append(item)
        tags = slots[item["slot"]]
        groups[tags["arm"]].append(item)
        display = "plus" if tags["augmented"] else "facts"
        groups[tags["arm"]+"_"+display].append(item)
        groups[display].append(item)
    return {name: dict(**usage_summary(group)[SOURCE],
                       echoed_high=sum(r["reported_effort"] == "high" for r in group),
                       retried_calls=sum(len(r["physical_attempts"]) > 1 for r in group),
                       recovered_attempts=sum(len(r["physical_attempts"])-1 for r in group))
            for name, group in groups.items()}



def repairs(plan, rows, items):
    """Translate v32's two reporting buckets. Both v33 product receipts hide the arguments."""
    witness = verify(plan, rows, [dict(r, display="shown" if r["display"] == "plus" else "withheld")
                                  for r in items])
    labels = {"shown": "plus", "withheld": "facts"}
    witness["summary"] = {arm+"_"+new: witness["summary"][arm+"_"+old]
                          for arm in ("current", "stale") for old, new in labels.items()}
    for w in witness["witnesses"]:
        w["display"] = labels[w["display"]]
    return witness


def derive(source, output):
    plan = load(source/"plan.json")
    ledger = load(source/"model-decisions.json")
    public = load(source/"actions.json")
    rows, stats = restore(plan, public, ledger)
    items = list(details(plan, rows, ledger, public["pipe_required"]))
    save(output/"scores.json", stats)
    save(output/"effects.json", tabulate(rows, items, stats))
    save(output/"costs.json", costs(plan, ledger))
    save(output/"repairs.json", repairs(plan, rows, items))
    save(output/"paths.json", {r["slot"]: r["outcome"] for r in rows})
    if items:
        with (output/"decisions.csv").open("x", encoding="utf8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(items[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(items)
    return dict(paths=len(items), reproduced_sha256=digest(canonical(rows)), p=stats["registered"]["two_sided_p"])


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(derive(args.source, args.output))
