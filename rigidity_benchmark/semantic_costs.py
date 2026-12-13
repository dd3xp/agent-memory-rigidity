"""Account for every original call, with joint-exact task token comparisons."""

from argparse import ArgumentParser
from copy import deepcopy
from pathlib import Path

from .analysis import usage_summary
from .runner import load, save
from .semantic_analysis import COMPARISONS

FIELDS = ("input_tokens", "output_tokens", "reasoning_tokens")


def project(audit):
    """Drop private text and provider identities; retain receipt hashes and costs."""
    keys = ("slot", "request_sha256", "model", "status", "reported_effort", "phase", "cohort",
            "arm", "world", "openness", "first_slot")
    return [{k: deepcopy(c[k]) for k in keys if k in c} |
            {"physical_attempts": deepcopy(c["physical_attempts"])} for c in audit]


def token_total(calls, field):
    values = [a["usage"].get(field) for c in calls for a in c["physical_attempts"]]
    return sum(values) if all(type(v) is int and v >= 0 for v in values) else None


def derive(report, ledger):
    if len({c["slot"] for c in ledger}) != len(ledger):
        raise ValueError("A paid decision was counted twice")
    for c in ledger:
        source = int(c["slot"].rsplit("-", 1)[1]) <= 64
        if (not 1 <= int(c["slot"].rsplit("-", 1)[1]) <= 640 or
                c["model"] != ("gpt-5.6-luna" if source else "gpt-6-luna") or
                (c["phase"] in ("learning", "memory")) != source or
                c["phase"] not in ("learning", "memory", "evaluation")):
            raise ValueError("The original paid phase or model differs")
    usage = usage_summary(ledger)
    if (usage != report["usage"] or len(ledger) != report["decision_calls"] or
            sum(v["physical_requests"] for v in usage.values()) != report["physical_model_requests"]):
        raise ValueError("Original total model accounting differs")
    phase = {p: usage_summary([c for c in ledger if c["phase"] == p])
             for p in ("learning", "memory", "evaluation")}
    if phase != report["usage_by_phase"]:
        raise ValueError("Original phase accounting differs")
    index, task_costs = {}, []
    remaining = {c["slot"] for c in ledger if c["phase"] == "evaluation"}
    for row in report["episodes"]:
        calls = sorted([c for c in ledger if c["phase"] == "evaluation" and
                        c["first_slot"] == row["first_slot"]], key=lambda c: c["slot"])
        slots = [f'formal-{row["first_slot"] + turn:03d}' for turn in range(len(row["states"]))]
        if [c["slot"] for c in calls] != slots or any(
                any(c[k] != row[k] for k in ("cohort", "arm", "world", "openness")) for c in calls):
            raise ValueError("A task has missing, extra or mismatched paid decisions")
        if any(c["request_sha256"] != state["request_sha256"]
               for c, state in zip(calls, row["states"])):
            raise ValueError("A token receipt has another request identity")
        remaining.difference_update(slots)
        key = row["cohort"], row["world"], row["openness"], row["arm"]
        if key in index:
            raise ValueError("Repeated task identity")
        index[key] = row, calls
        task_costs.append({k: row[k] for k in ("first_slot", "cohort", "world", "openness", "arm")} |
                          {"exact": row["result"]["exact"], "usage": usage_summary(calls)})
    if remaining or len(index) != 192:
        raise ValueError("Not all 192 assigned tasks were accounted")
    pairs = []
    for treatment, control in COMPARISONS:
        for h in range(1, 9):
            for world in ("stable", "changed"):
                for count in (1, 2, 4, 8):
                    (tr, tc), (cr, cc) = [index[h, world, count, arm] for arm in (treatment, control)]
                    joint = tr["result"]["exact"] and cr["result"]["exact"]
                    differences = {}
                    for field in FIELDS:
                        t, c = token_total(tc, field), token_total(cc, field)
                        differences[field] = t-c if joint and t is not None and c is not None else None
                    pairs.append({"comparison": treatment+"-"+control, "cohort": h,
                                  "world": world, "openness": count, "joint_exact": joint,
                                  "token_difference": differences})
    arms = ("facts", "procedural_note", "applicability_record")
    return {"usage": usage, "usage_by_phase": phase,
            "evaluation_by_arm": {a: usage_summary([c for c in ledger if c["phase"] == "evaluation" and c["arm"] == a]) for a in arms},
            "memory_by_arm": {a: usage_summary([c for c in ledger if c["phase"] == "memory" and c["arm"] == a]) for a in arms},
            "per_task": task_costs, "joint_exact_pairs": pairs,
            "failed_task_usage": usage_summary([c for c in ledger if c["phase"] == "evaluation" and
                not index[c["cohort"], c["world"], c["openness"], c["arm"]][0]["result"]["exact"]]),
            "accounting": "All physical attempts are charged once. Missing usage stays unknown. Pair differences require joint exactness and fully reported corresponding tokens. Reasoning is an output subset. Shared learning and the 16 memory writes are separate; no invented monetary tariff."}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = derive(load(args.source/"result.json"), load(args.source/"model-decisions.json"))
    save(args.output, result)
