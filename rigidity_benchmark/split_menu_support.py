"""Check what a matched workspace manipulation changes at the actual decision boundary."""
from copy import deepcopy
from dataclasses import replace

from .native_tools import SOURCE
from .review_routes import at_review, breadth
from .split_forks import _inspect
from .split_release import PAIRS
from .split_tools import FINAL, LOOKUP, request


def _wire(req):
    data = deepcopy(req.content)
    for row in data["available_workspaces"]:
        del row["kind"]
    if data["current_catalog"]:
        for row in data["current_catalog"]["verified_workspaces"]:
            del row["kind"]
    return replace(req, content=data).wire_bytes()


def _compare(left, right, phase, inputs):
    """Only the explicitly offered methods can differ. No normalization of past receipts."""
    delta = []
    for note in (None, inputs["note"]):
        a, b = (request(t, "private", SOURCE, phase, facts=inputs["facts"], note=note)
                for t in (left, right))
        if _wire(a) != _wire(b) or a.wire_bytes() == b.wire_bytes():
            raise ValueError("Menu twins must differ in offered methods alone")
        delta.append(len(a.wire_bytes()) - len(b.wire_bytes()))
    return delta


def _profile(task):
    result = breadth(task)
    if result["publish_as_is"]:
        return None
    old, = (o for o in result["options"] if o["workspace"] == task.case["anchor"])
    switch = min(o["work"] for o in result["options"] if o["workspace"] != old["workspace"])
    return dict(old=old["work"], cheapest=result["minimum"], cheapest_switch=switch,
                workspaces=result["best_workspaces"], methods=result["best_methods"])


def check_panels(states):
    """Read development histories once. Cold clones retain the candidate, not the staged files."""
    result = {}
    for cache in ("warm", "cold"):
        for width in (2, 3, 4):
            repairs, stable, sizes = [], 0, []
            for history in states.values():
                copies, inputs = history.inputs(("copies", width))
                methods, match = history.inputs(("distinct", width))
                if match != inputs:
                    raise ValueError("Different histories in paired menus")
                for target in PAIRS:
                    left, right = (at_review(tasks[target], cache) for tasks in (copies, methods))
                    if left.case["anchor"] != right.case["anchor"]:
                        raise ValueError("Unmatched initial workspace")
                    sizes.extend(_compare(left, right, LOOKUP, inputs))
                    sizes.extend(_compare(left, right, FINAL, inputs))
                    for t in (left, right):
                        _inspect(t, target)
                    sizes.extend(_compare(left, right, FINAL, inputs))
                    a, b = _profile(left), _profile(right)
                    if a is None and b is None:
                        stable += 1
                        continue
                    if a is None or b is None or (a | {"methods": b["methods"]}) != b:
                        raise ValueError("Different physical opportunity across menus")
                    repairs.append(dict(old=a["old"], best=a["cheapest"], switch=a["cheapest_switch"],
                                        best_workspaces=a["workspaces"], best_methods_copies=a["methods"],
                                        best_methods_distinct=b["methods"]))
            if not repairs or any(r != repairs[0] for r in repairs):
                raise ValueError("Do not pool heterogeneous menus")
            result[f"{cache}-{width}"] = dict(**repairs[0], stable=stable, changed=len(repairs),
                                             strictly_better=sum(r["old"] > r["best"] for r in repairs),
                                             wire_comparisons=len(sizes), min_byte_delta=min(sizes),
                                             max_byte_delta=max(sizes))
    return result
