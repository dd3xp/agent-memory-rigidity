"""Recover old orders, post-inspection forks and charges in the public mirror release."""
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .analysis import usage_summary
from .competitive_design import identity, instance
from .competitive_scoring import project_calls
from .mirror_design import (
    BLOCKS, CALL_CAP, COHORTS, EVALUATIONS, SOURCE, STUDY, allowed_slots, histories, open_design, prepare,
)
from .post_catalog_replay import acquisition, projection as redact, replay


def projection(report):
    safe = redact(report)
    for row, original in zip(safe["histories"], report["histories"], strict=True):
        row.update(block=original["block"], learned=original["learned"])
    return safe


def project_ledger(audit):
    labels = ("block", "learned", "current", "cell", "stable_rule", "note_first")
    return [row | {k: c[k] for k in labels if k in c}
            for row, c in zip(project_calls(audit), audit, strict=True)]


def registered_calls(report, plan, ledger):
    calls = {c["slot"]: c for c in ledger}
    owners = allowed_slots(plan)
    if (len(calls) != len(ledger) or len(calls) != report["decision_calls"]
            or sum(len(c["physical_attempts"]) for c in ledger) != report["physical_model_requests"]
            or usage_summary(ledger) != report["usage"] or any(
                usage_summary([c for c in ledger if c["phase"] == p]) != report["usage_by_phase"][p]
                for p in ("learning", "memory", "evaluation"))):
        raise ValueError("Different cost or decision count")
    if any(s not in owners or any(c[k] != v for k, v in owners[s].items()) for s, c in calls.items()):
        raise ValueError("Unregistered decision")
    return calls


def reconstruct(report, graphs, plan, ledger):
    if (report["study"] != STUDY or report["plan_sha256"] != digest(canonical(plan)+b"\n")
            or report["design_sha256"] != plan["design_sha256"] or report["evaluation_tasks"] != EVALUATIONS
            or report["cohorts"] != COHORTS or report["blocks"] != BLOCKS
            or report["learning_tasks"] != 2 * COHORTS or report["memory_writes"] != COHORTS
            or report["decision_ceiling"] != CALL_CAP or report["mode"] not in ("model", "scripted")):
        raise ValueError("Unexpected mirror release")
    calls = registered_calls(report, plan, ledger)
    with TemporaryDirectory() as tmp:
        root = Path(tmp)/"witness"
        prepare(root)
        if open_design(root) != (graphs, plan):
            raise ValueError("Design differs from the preregistered grid")
        for h, old in zip(histories(), report["histories"], strict=True):
            if any(h[k] != old[k] for k in ("cohort", "block", "learned")) or old["source_model"] != SOURCE:
                raise ValueError("History ownership or learned rule changed")
            cases = [c for c in graphs["learning"] if c["cohort"] == h["cohort"]]
            for outcome, case in zip(old["old_tasks"], cases, strict=True):
                acquisition(root, case, outcome, calls)
            memory = calls.pop(f'formal-{7*h["cohort"]:04d}')
            if memory["status"] != old["write"]["provider_status"]:
                raise ValueError("Different memory decision")
        held = {identity(c): c for c in graphs["evaluation"]}
        blind, gates = {}, Counter()
        for e, j in zip(report["episodes"], plan["schedule"], strict=True):
            h = j["cohort"]
            old = report["histories"][h-1]
            payload = e["states"][0]["payload_sha256"]
            if (blind.setdefault(h, payload) != payload or e["memory_sha256"] != old["memory_sha256"]
                    or e["historical_facts_sha256"] != old["facts_sha256"]
                    or e["memory_available"] != old["write"]["accepted"]):
                raise ValueError("Offered facts or memory differ")
            for state in [*e["states"], *(s for v in e["continuations"].values() for s in v["states"])]:
                if calls[state["slot"]]["note_first"] != j["note_first"]:
                    raise ValueError("Changed presentation bit")
            replay(instance(root, held.pop(identity(j))), e, j, calls)
            if e["gate"]["gate"] == "eligible":
                gates[j["block"], j["current"], j["level"]] += 1
    checks = {"histories": len(blind), "blocks": BLOCKS, "assignments": EVALUATIONS,
              "pre_catalog_differences": 0, "post_catalog_differences": 0,
              "matched_current_menus": sum(v == 2 for v in gates.values()),
              "unpaired_current_menus": sum(v == 1 for v in gates.values()),
              "both_unavailable": EVALUATIONS//2 - len(gates)}
    if held or calls or sum(gates.values()) != report["eligible_pairs"] or checks != report["exposure_checks"]:
        raise ValueError("Incomplete exposure or unmatched calls")
