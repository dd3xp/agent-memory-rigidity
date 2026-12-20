"""Project the verified private v19 run, then derive results from the public finite traces alone."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import csv
from pathlib import Path
import re

from research.build_reuse import canonical, digest
from .analysis import usage_summary
from .runner import load, save
from .selective_design import SOURCE, STUDY, allowed_slots
from .selective_graph import reconstruct, redact
from .selective_score import summarize

TOKENS = ("input_tokens", "output_tokens", "reasoning_tokens")
STATUSES = {"completed", "blocked", "invalid_tool", "output_limit"}
TRANSIENT = {"http_429", "http_500", "http_502", "http_503", "http_504",
             "incomplete_native_json", "incomplete_network_read"}


def project(plan, report, audit):
    """No free-form argument, private history, provider id or raw response is public."""
    allowed = allowed_slots(plan)
    enrolled = [{k: row[k] for k in ("owner", "deliveries", "note", "staged")}
                for row in report["enrollment"]["rows"]]
    decisions = [dict(slot=r["slot"], terminal=r["outcome"]["terminal"], commands=redact(r["commands"]))
                 for r in report["rows"]]
    public = dict(study=STUDY, enrolled=enrolled, decisions=decisions)
    ledger = []
    for c in audit:
        slot = c["slot"]
        if any(c[k] != v for k, v in allowed[slot].items()) or c["reported_effort"] not in (None, "high"):
            raise ValueError("Unregistered call metadata")
        physical = [{k: a[k] for k in ("status", "receipt_sha256", "usage")} for a in c["physical_attempts"]]
        ledger.append(dict(slot=slot, model=SOURCE, reported_effort=c["reported_effort"], status=c["status"],
                           physical_attempts=physical))
    rows, stats = restore(plan, public, ledger)
    expected = [dict(r, commands=redact(r["commands"])) for r in report["rows"]]
    if canonical(rows) != canonical(expected) or stats != summarize(plan, report):
        raise ValueError("Finite trace cannot reproduce the physical experiment")
    return public, ledger


def check_ledger(allowed, enrolled, rows, ledger):
    slots, receipts = {}, set()
    for c in ledger:
        slot = c["slot"]
        if (slot not in allowed or slot in slots or set(c) !=
                {"slot", "model", "reported_effort", "status", "physical_attempts"}
                or c["model"] != SOURCE or c["status"] not in STATUSES
                or c["reported_effort"] not in (None, "high") or not c["physical_attempts"]):
            raise ValueError("Unallowed decision")
        slots[slot] = c
        for i, a in enumerate(c["physical_attempts"], 1):
            expected = {c["status"]} if i == len(c["physical_attempts"]) else TRANSIENT
            sha = a["receipt_sha256"]
            if (set(a) != {"status", "receipt_sha256", "usage"} or a["status"] not in expected
                    or set(a["usage"]) != set(TOKENS) or not re.fullmatch("[a-f0-9]{64}", sha)
                    or sha in receipts or any(x is not None and (type(x) is not int or x < 0)
                                            for x in a["usage"].values())):
                raise ValueError("Bad, duplicated or unsafe attempt")
            receipts.add(sha)
    for h in enrolled:
        calls = [s in slots for s, meta in allowed.items() if meta["phase"] == "acquisition"
                 and meta["block"] == h["owner"]]
        if len(calls) != 5 or not all(calls[i] for i in (0, 2, 4)) or sum(calls[1:4:2]) < h["deliveries"]:
            raise ValueError("Incomplete acquisition costs")
    if {s for s in slots if allowed[s]["phase"] == "evaluation"} != {r["slot"] for r in rows}:
        raise ValueError("Evaluation receipts and action slots differ")
    for r in rows:
        if r["outcome"]["terminal"] == "execute" and slots[r["slot"]]["status"] != "completed":
            raise ValueError("Unfinished native call has an executable decision")


def restore(plan, public, ledger):
    allowed = allowed_slots(plan)
    enrolled = public["enrolled"]
    if (set(public) != {"study", "enrolled", "decisions"} or public["study"] != STUDY
            or any(set(r) != {"owner", "deliveries", "note", "staged"} or type(r["owner"]) is not int
                   for r in enrolled)):
        raise ValueError("Unexpected projection")
    outcomes, independently = reconstruct(plan, enrolled, public["decisions"])
    records = {r["slot"]: r for r in public["decisions"]}
    rows = [dict(**item, group=g["name"], commands=records[item["slot"]]["commands"],
                 outcome=outcomes[item["slot"]]) for g in plan["schedule"] for item in g["sequence"]
            if item["slot"] in outcomes]
    check_ledger(allowed, enrolled, rows, ledger)
    enrollment = dict(rows=enrolled, counts=dict(eligible=sum(h["staged"] for h in enrolled)))
    stats = summarize(plan, dict(study=STUDY, enrollment=enrollment, rows=rows))
    if stats["registered"] != independently:
        raise ValueError("Independent paired sign distribution disagrees")
    return rows, stats


def table(plan, rows):
    groups = {g["name"]: g for g in plan["schedule"]}
    for row in rows:
        g = groups[row["group"]]
        obs = row["outcome"]
        route = obs["path"]
        first = next((e for e in route if "edit" in e), None)
        read = next((e["site"] for e in route if "site" in e), "none")
        first_edit = first["edit"] if first else "no_computation"
        yield dict(slot=row["slot"], history=g["owner"], group=g["name"], panel=g["panel"],
                   width=g["width"], price=g["price"], goal=row["goal"], arm=row["arm"],
                   position=1 + int(row["arm"] != g["sequence"][0]["arm"]),
                   terminal=obs["terminal"], first_site=read, first_edit=first_edit,
                   first_method=first["action"] if first else "none",
                   first_right=first_edit == row["goal"], first_delivered=bool(
                       first_edit == row["goal"] and obs["delivered"]),
                   original_submitted=len(route) == 1 and route[0]["action"] == "publish",
                   delivered=obs["delivered"], efficient=obs["efficient"], dominated_old=obs["dominated_old"],
                   actions=len(route), work=obs["work"], minimum=obs["minimum"], excess=obs["excess"])


def paired(rows):
    """Keep both directions and ties. Do not reward a failed attempt for cheap non-delivery."""
    buckets = defaultdict(dict)
    for r in rows:
        key = (r["group"], r["goal"])
        if r["arm"] in buckets[key]:
            raise ValueError("Duplicated pair member")
        buckets[key][r["arm"]] = r
    left = [v["facts"] for v in buckets.values()]
    right = [v["note"] for v in buckets.values()]

    def metrics(items):
        return dict(**{k: sum(r[k] for r in items) for k in ("delivered", "efficient", "dominated_old",
                   "first_right", "first_delivered", "original_submitted", "actions", "work")},
                    arrived_excess=sum(r["excess"] for r in items if r["delivered"]),
                    failed_work=sum(r["work"] for r in items if not r["delivered"]),
                    first_edits=dict(Counter(r["first_edit"] for r in items)),
                    first_sites=dict(Counter(r["first_site"] for r in items)),
                    terminal=dict(Counter(r["terminal"] for r in items)))

    result = dict(n=len(buckets), facts=metrics(left), note=metrics(right))
    for field in ("first_delivered", "delivered", "efficient"):
        result[field] = dict(facts_only=sum(a[field] and not b[field] for a, b in zip(left, right)),
                             note_only=sum(b[field] and not a[field] for a, b in zip(left, right)),
                             both=sum(a[field] and b[field] for a, b in zip(left, right)),
                             neither=sum(not a[field] and not b[field] for a, b in zip(left, right)))
    both = [(a, b) for a, b in zip(left, right) if a["delivered"] and b["delivered"]]
    result["both_delivered"] = dict(n=len(both), facts_work=sum(a["work"] for a, b in both),
                                    note_work=sum(b["work"] for a, b in both))
    result["efficient_to_dominated_old"] = sum(a["efficient"] and b["dominated_old"] for a, b in both)
    result["dominated_old_to_efficient"] = sum(a["dominated_old"] and b["efficient"] for a, b in both)
    return result


def strata(items, stats):
    groups = defaultdict(list)
    copied = {(r["history"], r["goal"], r["price"]) for r in items if r["panel"] == "copies"}
    for r in items:
        condition = "stable" if r["goal"] == "neither" else "changed"
        if r["panel"] == "copies":
            groups["copy_"+condition].append(r)
            continue
        if r["width"] == 4 and (r["history"], r["goal"], r["price"]) in copied:
            groups["width4_support_"+condition].append(r)
        groups[condition].append(r)
        for k in ("price", "width", "history", "goal"):
            groups[f"{condition}_{k}_{r[k]}"].append(r)
        if condition == "changed":
            groups[f'changed_width_{r["width"]}_price_{r["price"]}'].append(r)
            first_arm = r["arm"] if r["position"] == 1 else {"note":"facts", "facts":"note"}[r["arm"]]
            groups["changed_first_"+first_arm].append(r)
    delta = stats["registered"]["net_facts_minus_note"]
    histories = {}
    for owner in sorted({j["owner"] for j in stats["joint"]}):
        rows = [r for r in stats["joint"] if r["owner"] == owner]
        net = sum(r["facts"]-r["note"] for r in rows)
        histories[str(owner)] = dict(net=net, net_omitting_history=delta-net)
    return dict(history=histories, contrasts={k:paired(v) for k,v in groups.items()})


def cost(plan, ledger):
    allowed = allowed_slots(plan)
    groups = defaultdict(list)
    for c in ledger:
        meta = allowed[c["slot"]]
        groups["all"].append(c)
        groups[meta.get("arm","acquisition")].append(c)
    return {key: dict(**usage_summary(group)[SOURCE],
                      echoed_high=sum(c["reported_effort"] == "high" for c in group),
                      retried_calls=sum(len(c["physical_attempts"]) > 1 for c in group),
                      recovered_attempts=sum(len(c["physical_attempts"])-1 for c in group))
            for key,group in groups.items()}


def derive(source, output):
    plan = load(source/"plan.json")
    ledger = load(source/"model-decisions.json")
    public = load(source/"actions.json")
    rows, stats = restore(plan, public, ledger)
    items = list(table(plan, rows))
    save(output/"scores.json", dict(registered=stats["registered"], eligible=stats["eligible"],
                                    enrolled=stats["enrolled"], joint=stats["joint"]))
    save(output/"strata.json", strata(items, stats))
    save(output/"costs.json", cost(plan, ledger))
    save(output/"paths.json", {r["slot"]:r["outcome"] for r in rows})
    if items:
        with (output/"decisions.csv").open("x", encoding="utf8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(items[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(items)
    return dict(paths=len(items), reproduced_sha256=digest(canonical(rows)), **stats["registered"])


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(derive(args.source, args.output))


if __name__ == "__main__":
    main()
