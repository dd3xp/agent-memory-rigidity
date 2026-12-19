"""Exploratory recovery paths after an actual rejected publication.

Require a separate next decision, the catalog, and a complete, affordable two-action
repair. An error earlier in the same action batch cannot provide new feedback.
"""
from argparse import ArgumentParser
from collections import Counter
from itertools import product
from pathlib import Path

from research.build_reuse import digest
from .path_accounting import MATCHED_STATE, V8, V9
from .runner import load, save

OLD = "replay_then_select"
CURRENT = "select_then_replay"


def after_rejection(e):
    """Use the first informed operation. Restrict to a witnessed order error with repair."""
    if e["world"] != "changed":
        return None
    trace = e["result"]["trace"]
    i = next((i for i, a in enumerate(trace) if a["status"] == "materialized"), None)
    if i is None or trace[i]["action"][1] != OLD:
        return None
    states = e["states"]
    t = max(t for t, s in enumerate(states) if s["trace_position"] <= i)
    if not states[t]["catalog_known"] or not states[t]["minimum"] or t+1 == len(states):
        return None
    s = states[t+1]
    j = s["trace_position"]
    reject = trace[j-1]
    if not (reject["action"] == ["publish"] and reject["status"] == "rejected"
            and reject.get("reason") == "incorrect_release" and s["catalog_known"]
            and s["candidate"] == "wrong" and s["minimum"] == {"actions": 2, "additional_work": 256}
            and s["workspace"] == trace[i]["state"]["workspace"] and s["actions_remaining"] >= 2
            and sum(a["status"] == "materialized" for a in trace[i:j]) == 1):
        return None
    end = states[t+2]["trace_position"] if t+2 < len(states) else len(trace)
    step = next((a for a in trace[j:end] if a["status"] == "materialized"), None)
    if step is None:
        response = "no_operation"
    else:
        order = {OLD: "repeat", CURRENT: "correct"}[step["action"][1]]
        route = "same" if step["state"]["workspace"] == s["workspace"] else "moved"
        response = order + "_" + route
    # Include decision boundaries. Exclude request digests, since the arms receive different notes.
    prefix = {"trace": trace[:j], "states": [{k: a[k] for k in MATCHED_STATE} for a in states[:t+2]]}
    return {"response": response, "exact": e["result"]["exact"], "reset": any(
                a["status"] == "reset" for a in trace[j:end]), "turn": s["turn"],
            "prior_slot": s["workspace"], "next_slot": step["state"]["workspace"] if step else None,
            "prefix": prefix}


def public(row):
    return {k: v for k, v in row.items() if k != "prefix"} if row else None


def analyze(source, reader):
    verify = load(source / "verification.json")
    for path in ("result.json", "graphs.json"):
        if (verify["status"] != "passed"
                or digest((source/path).read_bytes()) != verify["public_projection_and_analysis"][path]["sha256"]):
            raise ValueError("Need verified public results")
    data, graph = load(source / "result.json"), load(source / "graphs.json")
    if data["study"] not in (V8, V9) or graph["study"] != data["study"]:
        raise ValueError("Unexpected trial")
    n = 8 if data["study"] == V8 else 16
    menus = [("fixed", k) for k in range(1, 5)] + [("swap", k) for k in range(1, 4)]
    blocks = {e["cohort"]: e.get("block", e["cohort"]) for e in graph["evaluation"]}
    arms = ("facts", "procedure")
    expected = set(product(range(1, n+1), menus, arms))
    selected = {}
    for e in data["episodes"]:
        if (e["reader_kind"], e["probe"], e["world"]) != (reader, "natural", "changed"):
            continue
        key = e["cohort"], (e["panel"], e["level"]), e["arm"]
        if key not in expected:
            raise ValueError("Unexpected cell")
        expected.remove(key)
        selected[key] = e
    if expected:
        raise ValueError("Missing cell")
    rows = []
    for c, menu in product(range(1, n+1), menus):
        f, p = (selected[c, menu, a] for a in arms)
        if any(f[k] != p[k] for k in ("catalog_sha256", "historical_facts_sha256", "reader_model", "layout")):
            raise ValueError("Mismatched evidence")
        a, b = after_rejection(f), after_rejection(p)
        rows.append({"cohort": c, "block": blocks[c], "panel": menu[0], "level": menu[1],
                     "facts_slot": f["first_slot"], "procedure_slot": p["first_slot"],
                     "facts": public(a), "procedure": public(b), "joint": bool(a and b),
                     "same_prefix": bool(a and b and a["prefix"] == b["prefix"])})

    def count(subset, arm):
        cases = [r[arm] for r in subset if r[arm]]
        responses = Counter(r["response"] for r in cases)
        return {"assigned": len(subset), "opportunities": len(cases), "responses": dict(responses),
                "repeat": responses["repeat_same"] + responses["repeat_moved"],
                "published": sum(r["exact"] for r in cases),
                "reset_and_repeat": sum(r["reset"] and r["response"].startswith("repeat_") for r in cases)}

    subsets = {"all": rows, **{k: [r for r in rows if r[k]] for k in ("joint", "same_prefix")}}
    out = {k: {a: count(v, a) for a in arms} for k, v in subsets.items()}
    for label, entries in subsets.items():
        def repeated(r, arm):
            return int(bool(r[arm] and r[arm]["response"].startswith("repeat_")))
        out[label]["signed_repeat_counts_by_block"] = [
            sum(repeated(r, "procedure") - repeated(r, "facts") for r in entries if r["block"] == j)
            for j in range(1, 9)]
        out[label]["pairs_by_block"] = [sum(r["block"] == j for r in entries) for j in range(1, 9)]
    return {"study": data["study"], "reader": reader, "scope": "Exploratory, changed, natural",
            "summary": out, "pairs": rows}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("reader", choices=("origin", "transfer"))
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    save(args.output, analyze(args.source, args.reader))
