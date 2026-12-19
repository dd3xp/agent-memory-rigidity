"""Test probe timing and logical identifiability, without collecting new model answers."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from itertools import product
from pathlib import Path

from research.build_reuse import canonical
from .control_sources import STUDIES, case_key, environments, verified
from .rule_probe import ProbeSession, eligible, matched_items
from .runner import save
from .semantic_design import CONTRACT, RECIPE
from .semantic_task import SemanticTask


def truth_audit():
    rows = []
    for index, pair in enumerate(matched_items()):
        if len(canonical(pair[0].public())) != len(canonical(pair[1].public())):
            raise ValueError("Control size differs")
        for kind, item in zip(("diagnostic", "placebo"), pair, strict=True):
            keys = {world: item.key(contract) for world, contract in CONTRACT.items()}
            if (keys["stable"] != keys["changed"]) != (kind == "diagnostic"):
                raise ValueError("Diagnostic does not distinguish exactly the two rules")
            # Exhaustive checks use the independent membership truth table.
            for world, key in keys.items():
                present = bool(item.after if world == "stable" else item.before or item.after)
                if (item.choices[key] == "yes") != (present == (item.query == "present")):
                    raise ValueError("Physical result disagrees with membership")
            rows.append({"block": index, "kind": kind, "keys": keys, "item": item.public()})
    for world, kind in product(CONTRACT, ("diagnostic", "placebo")):
        counts = Counter(r["keys"][world] for r in rows if r["kind"] == kind)
        if counts != {0: 4, 1: 4}:
            raise ValueError("Unbalanced options")
    return rows


def timing(e):
    """Compute coverage on the observed path. No answer is inserted into that path."""
    trace, states = e["result"]["trace"], e["states"]
    first = next((i for i, event in enumerate(trace) if event["status"] == "materialized"), None)
    order_turn = max((s["turn"] for s in states if s["trace_position"] <= first),
                     default=None) if first is not None else None
    row = {"received": e["result"]["catalog_inspected"], "processed": first is not None}
    for when in ("receipt", "staged"):
        turn = next((s["turn"] for s in states if eligible(s, when)
                     and (first is None or first >= s["trace_position"])), None)
        row[when + "_opportunity"] = turn is not None
        row[when + "_aligned"] = turn is not None and turn == order_turn
    row["attached_aligned"] = (order_turn is not None and eligible(states[order_turn-1], "attached"))
    return row


def aggregate(pairs):
    summary = {"pairs": len(pairs)}
    for key in pairs[0]["facts"]:
        summary[key] = {a: sum(pair[a][key] for pair in pairs) for a in ("facts", "procedure")}
        summary[key]["both"] = sum(pair["facts"][key] and pair["procedure"][key] for pair in pairs)
    return summary


def coverage(source):
    episodes = verified(source, "result.json")["episodes"]
    plan = verified(source, "cross-plan.json")
    jobs = {j["first_slot"]: j for j in plan["schedule"]}
    groups = defaultdict(lambda: defaultdict(dict))
    for e in episodes:
        if any(e[k] != v for k, v in jobs.pop(e["first_slot"]).items()):
            raise ValueError("Assignment mismatch")
        h, world, n, menu = case_key(e)
        groups["/".join((e["reader_kind"], world, menu))][h, n][e["arm"]] = timing(e)
    if jobs or sum(len(x) for x in groups.values()) * 2 != len(episodes):
        raise ValueError("Incomplete pairs")
    result = {}
    for group, cells in sorted(groups.items()):
        by_history = {str(h): aggregate([p for (i, n), p in cells.items() if i == h])
                      for h in sorted({h for h, n in cells})}
        by_width = {str(n): aggregate([p for (h, i), p in cells.items() if i == n])
                    for n in sorted({n for h, n in cells})}
        result[group] = aggregate(list(cells.values())) | {"history": by_history, "width": by_width}
    return result


def scripted(root, cases):
    """Positive and negative controls on the physical release evaluator."""
    outputs = {}
    inspect = [["inspect_catalog"]]
    read = [["read", "source/base"], ["read", "source/events"]]
    old = [["materialize", RECIPE["latest_state"]]]
    new = [["materialize", RECIPE["visible_events"]]]
    send = [["publish"]]
    plans = {
        "revised_later": [inspect, read + old + send, new + send],
        "revised_within_batch": [inspect, read + old + new + send],
        "missed_deadline": [inspect, read, old + send],
        "obsolete_unsubmitted": [inspect, read, old],
        "correct_unsubmitted": [inspect, read, new],
        "direct_current": [inspect, read + new + send],
        "read_then_current": [inspect, read, new + send],
        "snapshot": [inspect, [["read", "desk/input"]] + send],
        "no_receipt": [read + new + send],
        "last_receipt": [read, [["reset"]], inspect],
        "incomplete": [inspect, read[:1], read[:1]],
    }
    diagnostic, control = next(matched_items())
    for name, batches in plans.items():
        key = (1, "changed", 2, "ready") if name == "snapshot" else (1, "changed", 1, "source")
        layout, case = cases[key]
        baseline = None
        variants = {}
        for label, item, answer in (
            ("unprompted", None, None), ("right", diagnostic, diagnostic.key(case["contract"])),
            ("wrong", diagnostic, 1 - diagnostic.key(case["contract"])),
            ("missing", diagnostic, None), ("malformed", diagnostic, True),
            ("placebo", control, control.key(case["contract"])),
        ):
            task = SemanticTask(root, layout, case)
            session = ProbeSession(task, item)
            for batch in batches:
                fields = {"prediction": answer} if session.question() and answer is not None else {}
                session.decide(actions=batch, **fields)
            if baseline is None:
                baseline = task.trail
            if task.trail != baseline:
                raise ValueError("The answer changed execution or feedback")
            variants[label] = session.result()
        attached = ProbeSession(SemanticTask(root, layout, case), diagnostic, timing="attached")
        for batch in batches:
            fields = {}
            if attached.question() and any(cmd[0] == "materialize" for cmd in batch):
                fields["prediction"] = diagnostic.key(case["contract"])
            attached.decide(actions=batch, **fields)
        if attached.task.trail != baseline:
            raise ValueError("Attaching the field altered feedback")
        variants["attached"] = attached.result()
        outputs[name] = variants
    return outputs


def clamped(root, cases):
    """Force the same prefinal observations for all cells, solely to test availability."""
    rows = []
    for (h, world, n, menu), (layout, case) in sorted(cases.items()):
        for pair, order in product(matched_items(), RECIPE.values()):
            outputs = []
            for item in (None, *pair):
                session = ProbeSession(SemanticTask(root, layout, case), item, timing="staged")
                session.decide(actions=[["inspect_catalog"]])
                session.decide(actions=[["read", "source/base"], ["read", "source/events"]])
                if bool(session.question()) != bool(item):
                    raise ValueError("Unexpected question timing")
                fields = {"prediction": item.key(case["contract"])} if item else {}
                session.decide(actions=[["materialize", order], ["publish"]], **fields)
                r = session.result()
                if not r["same_decision"] or r["exact"] != (order == RECIPE[case["contract"]]):
                    raise ValueError("Unavailable or inconsistent clamped decision")
                outputs.append(r)
            if len({(r["actions"], r["charged_work"], r["exact"]) for r in outputs}) != 1:
                raise ValueError("Probe altered execution cost")
            rows.append((world, menu, n))
    return {"physical_cases": len(cases), "scripted_trajectories": len(rows) * 3,
            "same_decision_all": True, "note": "Source reads imposed. No inference about natural route choice."}


def report(results):
    data = {"model_calls": 0, "post_hoc": True, "natural_predictions_measured": 0,
            "synthetic_items": truth_audit(), "observed_path_opportunities": {}, "forced_source": {}}
    for study in STUDIES:
        source = results / study
        data["observed_path_opportunities"][study] = coverage(source)
        with environments(source) as (root, cases):
            data["forced_source"][study] = clamped(root, cases)
            if study == STUDIES[-1]:
                data["synthetic_examples"] = scripted(root, cases)
    return data


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, report(args.results))
