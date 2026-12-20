"""Offline assay for a proposed producer-identity intervention. No inference."""
from argparse import ArgumentParser
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .availability_state import branch, presentation, start
from .review_routes import at_review
from .route_breadth import fork
from .runner import save
from .selective_control import target_for
from .split_control import process
from .split_prices import inspect
from .split_release import PAIRS, build
from .split_tools import menu


def prepare(task, workspace, orders, target):
    """Run the proposed producer on real files, check the whole product and expire it."""
    source = fork(task)
    process(source, workspace, orders)
    base = inspect(at_review(source, "cold"), target)
    result = base.check()
    if (result != ("verified" if orders == target else "mismatch")
            or start(base)["recipe"] != "|".join(orders)):
        raise ValueError("Producer changed recipe or verdict")
    return base


def receipt_request(base, slot, facts, text):
    """Put the originating workspace in one field. Keep raw receipts outside the prompt."""
    req = presentation(base, slot, facts, text, False)
    payload = req.content
    events = payload["actual_tool_receipts"]
    if [e["status"] for e in events] != ["read", "read", "materialized", "catalog_inspected"]:
        raise ValueError("Unexpected preparation trace")
    site = events[2]["state"]["workspace"]
    lookup = {r["workspace"]: r["kind"] for r in menu(base)}
    if (events[2]["action"] != [lookup[site], *base.recipe.split("|")]
            or [e["action"] for e in events[:2]] != [["read", site+"/0"], ["read", site+"/1"]]
            or events[2]["state"]["candidate_sha256"] != payload["checked_release"]["candidate_sha256"]):
        raise ValueError("Unverified producer attribution")
    payload["actual_tool_receipts"] = [
        dict(status=e["status"], actions_left=e["state"]["actions_left"],
             charged=e["state"]["artifact_bytes"]+e["state"]["operation_work"]+e["state"]["catalog_bytes"])
        for e in events
    ]
    payload["checked_release"]["producer_workspace"] = site
    return req


def mask(req):
    """Only the two-character workspace label may vary within each presentation."""
    data = json.loads(req.wire_bytes())
    part = data["contents"][0]["parts"][0]
    content = json.loads(part["text"])
    if content != req.content:
        raise ValueError("Wire rendering differs from the request")
    site = content["checked_release"].pop("producer_workspace")
    if (not isinstance(site, str) or len(site) != 2 or site not in {r["workspace"] for r in content["available_workspaces"]}
            or content["state"]["checked_release_available"] is not False):
        raise ValueError("Invalid workspace, stale product or invalid availability")
    part["text"] = canonical(content).decode("utf8")
    return digest(canonical(data))


def verify_case(task, old, target):
    """Test every possible producer against every subsequent computational route."""
    rows = menu(task)
    states, checks, inputs = set(), set(), {False: set(), True: set()}
    wire_lengths = {False: set(), True: set()}
    counter = 0
    for producer in rows:
        base = prepare(task, producer["workspace"], old, target)
        start_state = branch(base, False)
        states.add(digest(canonical(start_state.observation())))
        checks.add(digest(canonical(base.candidate)))
        for text in (None, "Synthetic procedure."):
            req = receipt_request(base, "fixture", [], text)
            inputs[bool(text)].add(mask(req))
            wire_lengths[bool(text)].add(len(req.wire_bytes()))
            if req.content["checked_release"]["producer_workspace"] != producer["workspace"]:
                raise ValueError("Producer is missing from wire input")
        for choice in rows:
            for orders in PAIRS:
                result = fork(start_state)
                actual = choice["workspace"]
                events = result.apply([["read", k] for k in task.families[actual]]
                                      + [[choice["kind"], *orders], ["publish"]])
                if ([e["status"] for e in events[:3]] != ["read", "read", "materialized"]
                        or events[3]["status"] != ("published" if orders == target else "rejected")
                        or result.published != (orders == target) or result.operation_work != 1024
                        or result.artifact_bytes != 23552 or result.catalog_bytes != 768):
                    raise ValueError("Unequal route, solution or prices")
                counter += 1
    if (any(len(s) != 1 for s in (states, checks, *inputs.values(), *wire_lengths.values()))
            or inputs[True] == inputs[False]):
        raise ValueError("Uncontrolled physical or request difference")
    return dict(methods=len(rows), checked_routes=counter, candidate_sha256=checks.pop(),
                mask_f=inputs[False].pop(), mask_w=inputs[True].pop(),
                bytes_f=wire_lengths[False].pop(), bytes_w=wire_lengths[True].pop())


def qualify(root):
    rows = []
    for j, old in enumerate(PAIRS):
        for width in range(1, 5):
            for goal in ("neither", "east", "west"):
                target = target_for(old, goal)
                task = build(root/str(j)/str(width)/goal, 961139+j, 81617+j, "distinct", width, target)
                rows.append(dict(old=list(old), goal=goal, **verify_case(task, old, target)))
    if len({r["candidate_sha256"] for r in rows}) != len(PAIRS):
        raise ValueError("Checked product should be fixed within a history")
    return dict(offline_only=True, model_calls=0, synthetic=True, cases=rows,
                scenes=len(rows), producers=sum(r["methods"] for r in rows),
                routes=sum(r["checked_routes"] for r in rows))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as folder:
        save(args.output, qualify(Path(folder)))
