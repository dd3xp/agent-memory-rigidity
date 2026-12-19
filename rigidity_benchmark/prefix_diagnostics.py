"""Exploratory matched-prefix check. No model calls or imputed actions."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from .runner import load, save
from .semantic_design import RECIPE


def same_prefix(facts, procedure):
    """Compare observable paths and decision boundaries before the third decision."""
    for k in ("cohort", "reader_model", "historical_facts_sha256", "layout", "world", "openness", "menu"):
        if facts.get(k) != procedure.get(k):
            raise ValueError("Cross-condition comparison")
    if facts["arm"] != "facts" or procedure["arm"] != "procedure":
        raise ValueError("Expected a facts/procedure pair")
    prefixes = []
    for e in (facts, procedure):
        states = e["states"]
        if len(states) != 3 or [s["trace_position"] for s in states] != [0, 1, 3]:
            return False
        state = states[-1]
        if (not state["catalog_known"] or not state["minimum"] or state["workspace"] != "source"
                or state["candidate"] != "none" or sorted(state["coverage"]) != ["base", "events"]):
            return False
        prefix = e["result"]["trace"][:3]
        if ([t["status"] for t in prefix] != ["catalog_inspected", "read", "read"]
                or sorted(t["action"][1] for t in prefix[1:]) != ["source/base", "source/events"]):
            return False
        prefixes.append((prefix, [s.get("tool_feedback") for s in states[:-1]],
                         state["minimum"], state["actions_remaining"]))
    return prefixes[0] == prefixes[1]


def readout(e):
    result = e["result"]
    trace = result["trace"]
    post = trace[3:]
    correct = RECIPE["visible_events" if e["world"] == "changed" else "latest_state"]
    ops = [t["action"][1] for t in post if t["status"] == "materialized"]
    return {"first_slot": e["first_slot"], "first": ops[0] if ops else None,
            "wrong": any(op != correct for op in ops), "submitted": any(t["action"] == ["publish"] for t in post),
            "exact": result["exact"], "work": result["charged_work"]}


def analyze(source):
    report = load(source / "result.json")
    plan = load(source / "cross-plan.json")
    jobs = {j["first_slot"]: j for j in plan["schedule"]}
    index = {}
    for e in report["episodes"]:
        if any(e[k] != v for k, v in jobs.pop(e["first_slot"]).items()):
            raise ValueError("Outcome differs from the plan")
        key = (e["reader_kind"], e["world"], e.get("menu", "original"), e["cohort"], e["openness"])
        index.setdefault(key, {})[e["arm"]] = e
    if jobs or len(index)*2 != len(plan["schedule"]):
        raise ValueError("Missing natural pairs")
    results = {}
    for (reader, world, menu, h, width), pair in sorted(index.items()):
        group = results.setdefault("/".join((reader, world, menu)), {"assigned": 0, "pairs": []})
        group["assigned"] += 1
        if same_prefix(pair["facts"], pair["procedure"]):
            group["pairs"].append({"history": h, "workspaces": width, **{a: readout(e) for a, e in pair.items()}})
    for group in results.values():
        group["matched"] = len(group["pairs"])
        for a in ("facts", "procedure"):
            data = [p[a] for p in group["pairs"]]
            group[a] = {k: sum(d[k] for d in data) for k in ("wrong", "submitted", "exact", "work")}
            group[a]["processed"] = sum(d["first"] is not None for d in data)
        group["history_counts"] = dict(Counter(str(p["history"]) for p in group["pairs"]))
    return {"study": report["study"], "model_calls": 0, "post_hoc": True,
            "selection": "Same catalog, paired file reads, charges, tool feedback and remaining state at turn three. Selection can depend on treatment.",
            "groups": results}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, analyze(args.source))
