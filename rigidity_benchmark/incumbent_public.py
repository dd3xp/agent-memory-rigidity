"""Project the verified private v21 run, then derive results from the public finite traces alone."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import csv
from pathlib import Path
import re

from research.build_reuse import canonical, digest
from .analysis import usage_summary
from .runner import load, save
from .incumbent_design import SOURCE, STUDY, allowed_slots
from .selective_graph import Graph, redact, sign_distribution
from .incumbent_control import equal_menu
from .incumbent_old_paths import finite_learning, replay
from .selective_public import table, paired
from .incumbent_score import summarize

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
    public = dict(study=STUDY, enrolled=enrolled, decisions=decisions, lessons=finite_learning(plan, report["histories"]))
    ledger = []
    for c in audit:
        slot = c["slot"]
        if any(c[k] != v for k, v in allowed[slot].items()) or c["reported_effort"] not in (None, "high"):
            raise ValueError("Unregistered call metadata")
        physical = [{k: a[k] for k in ("status", "receipt_sha256", "usage")} for a in c["physical_attempts"]]
        ledger.append(dict(slot=slot, model=SOURCE, reported_effort=c["reported_effort"], status=c["status"],
                           physical_attempts=physical))
    rows, stats, _ = restore(plan, public, ledger)
    expected = [dict(r, commands=redact(r["commands"])) for r in report["rows"]]
    if canonical(rows) != canonical(expected) or stats != summarize(plan, report):
        raise ValueError("Finite trace cannot reproduce the physical experiment")
    return public, ledger


def check_ledger(allowed, rows, ledger):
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
    expected = {s for s in allowed if allowed[s]["phase"] == "acquisition"} | {r["slot"] for r in rows}
    if set(slots) != expected:
        raise ValueError("Calls do not match design and eligible sources")
    for r in rows:
        status = slots[r["slot"]]["status"]
        if status not in {"execute": {"completed"}, "refusal": {"blocked"},
                          "invalid": {"completed", "invalid_tool"}, "output_limit": {"output_limit"}}[r["outcome"]["terminal"]]:
            raise ValueError("Native call and graph disagree")
    return slots


def restore(plan, public, ledger):
    allowed = allowed_slots(plan)
    enrolled = public["enrolled"]
    if (set(public) != {"study", "enrolled", "decisions", "lessons"} or public["study"] != STUDY
            or any(set(r) != {"owner", "deliveries", "note", "staged"} or type(r["owner"]) is not int
                   for r in enrolled)):
        raise ValueError("Unexpected projection")
    learners = set()
    lessons = []
    if len(public["lessons"]) != 16:
        raise ValueError("Missing attempts")
    for person, entry in zip(plan["acquisition"], enrolled, strict=True):
        h = entry["owner"]
        if h != person["lesson"]["owner"]:
            raise ValueError("Mismatched history")
        old = [replay(person, i, public["lessons"][2*(h-1)+i]) for i in range(2)]
        if sum(r["outcome"] == "delivered" for r in old) != entry["deliveries"]:
            raise ValueError("Missing physical delivery witness")
        lessons.extend(old)
        if entry["staged"]:
            learners.add(h)
    stream, records = iter(public["decisions"]), []
    for g in plan["schedule"]:
        if g["owner"] not in learners:
            continue
        p = plan["acquisition"][g["owner"]-1]
        menu = equal_menu(p["menu_seed"], g)
        for assigned in g["sequence"]:
            d = next(stream, None)
            if not d or set(d) != {"slot", "commands", "terminal"} or d["slot"] != assigned["slot"]:
                raise ValueError("Unknown or out-of-order decision")
            graph = Graph(menu, p["lesson"]["orders"], assigned["goal"])
            out = graph.evaluate(d["terminal"], d["commands"])
            graph.distance.cache_clear()
            records.append(dict(**assigned, group=g["name"], commands=d["commands"], outcome=out))
    sentinel = object()
    if next(stream, sentinel) is not sentinel:
        raise ValueError("Additional decision")
    slots = check_ledger(allowed, records, ledger)
    for old in lessons:
        status = slots[old["slot"]]["status"]
        expected = {"model_invalid_tool": "invalid_tool", "model_output_limit": "output_limit",
                    "model_blocked": "blocked"}.get(old["outcome"], "completed")
        if status != expected:
            raise ValueError("Historical receipt mismatch")
    for person, entry in zip(plan["acquisition"], enrolled, strict=True):
        key = person["slots"][f'old-{entry["owner"]}-write']
        if entry["note"] and slots[key]["status"] != "completed":
            raise ValueError("Missing successful writer")
    enrollment = dict(rows=enrolled, counts=dict(eligible=len(learners)))
    stats = summarize(plan, dict(study=STUDY, enrollment=enrollment, rows=records))
    # Recount using raw single-command batches and physical acceptances alone.
    changes = Counter()
    for i in range(0, len(records), 2):
        first, second = records[i:i+2]
        if first["goal"] == "neither":
            continue
        f, n = sorted((first, second), key=lambda r: r["arm"])
        pos = (n["commands"] == ["publish"] and f["outcome"]["delivered"])
        neg = (f["commands"] == ["publish"] and n["outcome"]["delivered"])
        changes[int(pos)-int(neg)] += 1
    ref = sign_distribution(changes[1], changes[-1], sum(changes.values()))
    reg = stats["registered"]
    if (reg["net"], reg["two_sided_p"], reg["n"]) != (ref["net_facts_minus_note"], ref["two_sided_p"], ref["n"]):
        raise ValueError("Recount of exact signs disagrees")
    return records, stats, lessons


def details(plan, records):
    # V21 randomizes exposure order separately for every goal, unlike the v19 group order.
    for i, r in enumerate(table(plan, records)):
        r["position"] = 1 + i % 2
        r["first_arm"] = records[i-i%2]["arm"]
        yield r


def cost_of_paths(bucket):
    """Report the common sunk prefix separately. No shortfall credit on a failure."""
    rows = {}
    for arm in ("facts", "note"):
        subset = [r for r in bucket if r["arm"] == arm]
        ok = [r for r in subset if r["delivered"]]
        bad = [r for r in subset if not r["delivered"]]
        prefix = len(subset) * (5888*2 + 512 + 768)
        if any(r["minimum"] != (0 if r["goal"] == "neither" else 12288) for r in subset):
            raise ValueError("Unexpected path price")
        floor = sum(r["minimum"] for r in ok)
        excess = sum(r["excess"] for r in ok)
        failed = sum(r["work"] for r in bad)
        if floor + excess + failed != sum(r["work"] for r in subset):
            raise ValueError("Unbalanced work decomposition")
        signal = Counter((r["goal"], r["first_edit"], r["delivered"]) for r in subset)
        rows[arm] = dict(common_work_per_assigned_decision=13056, common_work=prefix,
                         required_on_success=floor, excess_on_success=excess, spent_on_failures=failed,
                         materialized=sum(r["first_edit"] != "no_computation" for r in subset),
                         paid_but_failed=sum(r["work"] > 0 for r in bad),
                         unchanged_first_recipe=sum(r["first_edit"] == "neither" for r in subset),
                         goal_edit_delivery=[dict(goal=g, edit=e, delivered=d, n=n)
                                             for (g, e, d), n in sorted(signal.items())])
    return rows


def stratify(items, stats):
    def category(r):
        if r["original_submitted"]:
            return "direct"
        return "other_delivery" if r["delivered"] else "other_failure"

    groups = defaultdict(list)
    for r in items:
        s = "stable" if r["goal"] == "neither" else "changed"
        for label in (s, f'{s}_h{r["history"]}', f'{s}_w{r["width"]}', f'{s}_{r["first_arm"]}_first',
                      "side_"+r["goal"]):
            groups[label].append(r)
    result = {}
    for label, bucket in groups.items():
        transitions = Counter()
        for i in range(0, len(bucket), 2):
            f, n = sorted(bucket[i:i+2], key=lambda r: r["arm"])
            transitions[category(f),category(n)] += 1
        result[label] = paired(bucket)
        result[label]["work_breakdown"] = cost_of_paths(bucket)
        if bucket[0]["goal"] != "neither":
            result[label]["paired_direct_loss"] = dict(
                note_failed_direct=transitions["other_delivery", "direct"],
                facts_failed_direct=transitions["direct", "other_delivery"])
        result[label]["facts_to_note"] = [dict(facts=a, note=b, n=k) for (a, b), k in sorted(transitions.items())]
    by_history = {}
    by_menu = defaultdict(Counter)
    for r in stats["changed"]:
        key = r["owner"]
        by_history[key] = by_history.get(key, 0) + r["delta"]
        for arm in ("facts", "note"):
            by_menu[r["group"]][arm] += r[arm]["first_and_delivered"]
    return dict(contrasts=result, history={str(h): dict(net=v, omitting=sum(by_history.values())-v)
                                          for h, v in by_history.items()},
                joint={group: {a: int(count == 2) for a, count in c.items()} for group, c in by_menu.items()})


def cost(plan, ledger):
    allowed = allowed_slots(plan)
    groups = defaultdict(list)
    for c in ledger:
        meta = allowed[c["slot"]]
        groups["all"].append(c)
        groups[meta.get("arm", "acquisition")].append(c)
    return {key: dict(**usage_summary(group)[SOURCE],
                      echoed_high=sum(c["reported_effort"] == "high" for c in group),
                      retried_calls=sum(len(c["physical_attempts"]) > 1 for c in group),
                      recovered_attempts=sum(len(c["physical_attempts"])-1 for c in group))
            for key, group in groups.items()}


def derive(source, output):
    plan = load(source/"plan.json")
    ledger = load(source/"model-decisions.json")
    public = load(source/"actions.json")
    rows, stats, lessons = restore(plan, public, ledger)
    items = list(details(plan, rows))
    save(output/"scores.json", stats)
    save(output/"learning.json", lessons)
    save(output/"strata.json", stratify(items, stats))
    save(output/"costs.json", cost(plan, ledger))
    save(output/"paths.json", {r["slot"]: r["outcome"] for r in rows})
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
