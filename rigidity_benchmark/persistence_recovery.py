"""Decide eligibility and lock a final pair without seeing either continuation."""
from dataclasses import dataclass
import json
from math import comb

from research.build_reuse import canonical, digest
from .persistence_design import LAST, request, slot
from .repair import eligibility
from .semantic_design import RECIPE


@dataclass(frozen=True)
class Pair:
    order: tuple
    shared_sha256: str
    rejected_order: str
    requests: tuple

    def checkpoint(self):
        return dict(order=list(self.order), shared_sha256=self.shared_sha256, rejected_order=self.rejected_order,
                    slots=[r.slot for r in self.requests], payloads=[r.payload_sha256 for r in self.requests])


def _without_note(req, expected):
    body = json.loads(req.wire_bytes())
    part = body["contents"][0]["parts"][0]
    data = json.loads(part["text"])
    if (("saved_experience" in data) != (expected is not None)
            or data.pop("saved_experience", None) != expected or data["historical_facts"]):
        raise ValueError("Incorrect history on wire")
    part["text"] = data
    return canonical(body)


def lock_pair(task, job, states, terminal, second, *, outdated_note):
    """Refuse a repeated, invented or unaffordable rejection and a changed carrier."""
    gate = eligibility(task, states, terminal)
    if gate != "eligible":
        return gate, None
    if task.trail[-2]["status"] != "materialized":
        return "non_adjacent", None
    if (not outdated_note or second.slot != slot(job, 2, "outdated")
            or states[-1]["payload_sha256"] != second.payload_sha256
            or second.content["saved_experience"] != outdated_note
            or second.content["current_catalog"] != task.catalog
            or second.content["actual_tool_receipts"] != task.trail[:1]
            or states[-1]["trace_position"] != 1 or task.trail[0]["status"] != "catalog_inspected"):
        raise ValueError("Different parent or exposure")
    _without_note(second, outdated_note)
    order = tuple(job["final_pair"])
    if sorted(order) != sorted(LAST):
        raise ValueError("Repeated or missing arm")
    reqs = []
    bodies = []
    for branch in order:
        note = outdated_note if branch == "keep" else None
        req = request(task, job, 3, branch, note=note, feedback=states[-1]["tool_feedback"])
        bodies.append(_without_note(req, note))
        reqs.append(req)
    if bodies[0] != bodies[1] or reqs[0].payload_sha256 == reqs[1].payload_sha256:
        raise ValueError("Different counterfactual context or missing note")
    wrong = task.trail[-2]["action"][1]
    if wrong == RECIPE[task.case["contract"]]:
        raise ValueError("Unverified rejected order")
    return gate, Pair(order, digest(bodies[0]), wrong, tuple(reqs))


def first_order(events, rejected_order):
    """A skipped operation remains separately observable even when the endpoint is zero."""
    if rejected_order not in RECIPE.values():
        raise ValueError("Unknown rejected order")
    for event in events:
        if event["status"] == "materialized":
            order = event["action"][1]
            if order not in RECIPE.values():
                raise ValueError("Unknown continuation order")
            return "repeat" if order == rejected_order else "switch"
    return "none"


def paired_reference(rows):
    """Exact two-sided randomization reference across independently randomized eligible forks."""
    counts = {k: {x: 0 for x in ("repeat", "switch", "none")} for k in LAST}
    seen = set()
    worse = better = 0
    for row in rows:
        key = row["folder"]
        if key in seen:
            raise ValueError("Duplicate pair")
        seen.add(key)
        for arm in LAST:
            if row[arm] not in counts[arm]:
                raise ValueError("Unresolved trial")
            counts[arm][row[arm]] += 1
        diff = int(row["keep"] == "repeat") - int(row["withdraw"] == "repeat")
        worse += diff > 0
        better += diff < 0
    n = len(seen)
    m = worse + better
    extreme = sum(comb(m, i) for i in range(m+1) if abs(2*i-m) >= abs(worse-better))
    return dict(n=n, counts=counts, only_keep=worse, only_withdraw=better,
                difference=(worse-better)/n if n else None,
                reference=dict(extreme=extreme, permutations=2**m,
                               p_two_sided=extreme/2**m) if n else None)
