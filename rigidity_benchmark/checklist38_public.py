"""Rebuild 128 decisions using only bounded actions, costs and the preregistered plan."""
from argparse import ArgumentParser
from collections import defaultdict
import csv
import re
from pathlib import Path

from research.build_reuse import canonical, digest
from .analysis import usage_summary
from .checklist38_design import ATTEMPT_CAP, CAP, READER, STUDY, allowed_slots
from .checklist38_score import endpoint, summarize
from .checklist37_tables import aggregate, recount
from .diversity_state import sites
from .incumbent_public import STATUSES, TOKENS, TRANSIENT
from .plan_endpoints import endpoints
from .rebuild_state import EmptyGraph, redact
from .runner import load, save
from .selective_graph import METHODS
from .split_control import edit_mask
from .split_release import PAIRS


RETRIED = TRANSIENT - {"incomplete_native_json"} | {"incomplete_responses_stream"}


def check_ledger(allowed, rows, ledger):
    slots, receipts = {}, set()
    for c in ledger:
        slot = c["slot"]
        if (slot not in allowed or slot in slots or set(c) !=
                {"slot", "model", "reported_effort", "status", "physical_attempts"}
                or c["model"] != READER or c["status"] not in STATUSES
                or c["reported_effort"] != "high" or not c["physical_attempts"]):
            raise ValueError("Unallowed decision")
        slots[slot] = c
        for i, a in enumerate(c["physical_attempts"], 1):
            expected = {c["status"]} if i == len(c["physical_attempts"]) else RETRIED
            sha = a["receipt_sha256"]
            if (set(a) != {"status", "receipt_sha256", "usage"} or a["status"] not in expected
                    or set(a["usage"]) != set(TOKENS) or not re.fullmatch("[a-f0-9]{64}", sha)
                    or sha in receipts or any(x is not None and (type(x) is not int or x < 0)
                                            for x in a["usage"].values())):
                raise ValueError("Bad, duplicated or unsafe attempt")
            charged = a["usage"]
            tokens, thinking = charged["output_tokens"], charged["reasoning_tokens"]
            if tokens is not None and thinking is not None and thinking > tokens:
                raise ValueError("Reasoning cannot exceed reported output")
            receipts.add(sha)
        last = c["physical_attempts"][-1]["usage"]["output_tokens"]
        if last is None or (c["status"] == "completed" and last > 8192):
            raise ValueError("Missing output accounting or unscored overrun")
    expected = {s for s in allowed if allowed[s]["phase"] == "acquisition"} | {r["slot"] for r in rows}
    if set(slots) != expected:
        raise ValueError("Calls do not match design and eligible sources")
    for r in rows:
        status = slots[r["slot"]]["status"]
        if status not in {"execute": {"completed"}, "refusal": {"blocked"},
                          "invalid": {"completed", "invalid_tool"}, "output_limit": {"output_limit"}}[r["outcome"]["terminal"]]:
            raise ValueError("Native call and graph disagree")
    return slots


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
    recount(records, stats["registered"])
    return records, stats


def details(plan, rows, ledger, pipe):
    """Read the final method and site from actual execution, not stated preferences."""
    slots = allowed_slots(plan)
    costs_by_slot = {c["slot"]: c["physical_attempts"][-1]["usage"] for c in ledger}
    positions = {x["slot"]: (i+1, 1+i%4) for g in plan["schedule"] for i, x in enumerate(g["sequence"])}
    for row in rows:
        slot, ref, target = row["slot"], row["reference"], row["target"]
        source = slots[slot]["block"]
        group = plan["schedule"][source-1]
        menu = sites(group["menu_seed"], row["width"], row["rotation"])
        graph = EmptyGraph(menu, PAIRS[ref], row["goal"])
        info = endpoints(graph, row)
        graph.distance.cache_clear()
        obs, cmds = row["outcome"], row["commands"] or []
        mark = endpoint(obs, row["commands"], ref, target)
        path, absolute = obs["path"], mark["absolute"]
        boundary = info["boundary"] or {}
        active = first = None
        for command, edge in zip(cmds, path):
            if edge["status"] == "read":
                active = command.split()[1].split("/")[0]
                first = first or active
            if edge["status"] == "reset":
                active = None
            if edge["status"] == "materialized" and menu[active][0] != edge["action"]:
                raise ValueError("Method inconsistent with files")
        route = wrong = prefix = None
        if mark["submitted"]:
            route = active + "/" + path[-2]["action"]
            wrong = edit_mask(PAIRS[target], PAIRS[absolute])
            prefix = " ; ".join(cmds[:-2])
        stop = boundary.get("stop", path[-1]["status"] if path else obs["terminal"])
        seat, position = positions[slot]
        yield dict(slot=slot, source_slot=row["source_slot"], source_scene=row["source_scene"],
                   block=source, writer=row["writer"], scene=row["scene"], width=row["width"],
                   changed=row["changed"], arm=row["arm"], position=seat, within=position,
                   reference=ref, target=target, first_example=edit_mask(PAIRS[target], PAIRS[row["examples"][0]]),
                   first_site=first, first_method=menu[first][0] if first else None, route=route, prefix=prefix,
                   executed=len(path), terminal=obs["terminal"], wrong_sides=wrong, stop=stop,
                   scheduled_correct=info["scheduled_correct"], scheduled_pair=info["terminal_pair"],
                   min_suffix_actions=boundary.get("min_suffix_actions"), inserted_read=boundary.get("inserted_read"),
                   efficient=obs["efficient"], excess=obs["excess"], catalog=768, total=768+obs["work"],
                   pipe_required=slot in pipe, **mark, **costs_by_slot[slot])


def costs(plan, ledger):
    slots = allowed_slots(plan)
    groups = defaultdict(list)
    for item in ledger:
        groups["all"].append(item)
        spec = slots[item["slot"]]
        groups[spec["arm"]].append(item)
    return {name: dict(**usage_summary(group)[READER],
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
    save(output/"strata.json", aggregate(items))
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
