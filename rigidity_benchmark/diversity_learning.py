"""Two real learning episodes followed by one self-authored workflow."""
from dataclasses import asdict

from research.build_reuse import canonical
from .analysis import usage_summary
from .diversity_syntax import order_request
from .incumbent_design import SOURCE, old_slots
from .incumbent_learning import last_turn
from .runner import Reply
from .split_forks import _call
from .split_learning import RULES, _inputs, _write
from .split_prices import inspect
from .split_release import build
from .split_tools import FINAL, menu


def learn(root, lesson, adapter):
    """No voluntary lookup slot, borrowed history, prefilled solution or fallback workflow."""
    slots = old_slots(lesson.owner)
    facts, calls, decisions, inputs = [], [], [], []

    def capture(req):
        key = req.sha256
        reply = adapter(req)
        if not reply.attempts or not reply.response_id or key != req.sha256:
            raise ValueError("Missing receipt or changed input")
        decisions.append(dict(slot=req.slot, request_sha256=key, reply=asdict(reply)))
        return reply

    for i, seed in enumerate(lesson.seeds):
        empty = build(root/str(i), seed, seed+37, "distinct", 1, lesson.orders)
        task = inspect(empty, lesson.orders)
        inputs.append(_inputs(task))
        data = dict(operation=FINAL, rules=RULES, state=task.observation(), current_catalog=task.catalog,
                    available_workspaces=menu(task), historical_facts=facts, decisions_left=1,
                    actual_tool_receipts=[dict(action=e["action"], status=e["status"]) for e in task.trail])
        slot = slots[f"old-{lesson.owner}-{i}-{FINAL}"]
        req = last_turn(order_request(slot, data))
        answer, error = _call(capture, req, calls)
        terminal = error
        if not error:
            last = task.apply(answer["actions"])[-1]
            terminal = "delivered" if task.published else last.get("reason", "not_submitted")
        events = [{k: e[k] for k in ("action", "status", "reason") if k in e} for e in task.trail]
        facts.append(dict(outcome=terminal, events=events, observed_catalog=task.catalog,
                          work=task.artifact_bytes+task.catalog_bytes+task.operation_work))
    note = _write(slots[f"old-{lesson.owner}-write"], facts, capture, calls)
    return dict(owner=lesson.owner, inputs=inputs, facts=facts, note=note, decisions=decisions,
                usage=usage_summary(calls)), calls


def _replay(root, lesson, history):
    stream = iter(history["decisions"])

    def read(req):
        d = next(stream, None)
        if not d or req.slot != d["slot"] or req.sha256 != d["request_sha256"]:
            raise ValueError("Different historical inputs or owner")
        return Reply(**d["reply"])

    actual, _ = learn(root, lesson, read)
    if next(stream, None) is not None or canonical(actual) != canonical(history):
        raise ValueError("Unverified old outcome or workflow")
    return actual
