"""Scripted, offline learning failures and eligibility checks. No provider or model data."""
from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .runner import Reply, save
from .semantic_design import RECIPE
from .split_learning import Assignment, Lesson, bind, enrollment, learn
from .split_menu_support import check_panels
from .split_release import ORDERS, PAIRS, STREAMS
from .split_tools import INSPECT, LOOKUP

# Two source assignments followed by one writer attempt. Never replace a failed lesson.
CASES = (
    ("deliver", "deliver", "record"),
    ("wrong", "deliver", "record"),
    ("revise", "wrong", "record"),
    ("wrong", "wrong", "record"),
    ("deliver", "deliver", "blocked"),
    ("lookup_limit", "deliver", "long"),
    ("invalid_final", "wrong", "record"),
    ("deliver", "deliver", "contradict"),
)


def assignments():
    return [Assignment(Lesson(i, (195000+2*i, 195001+2*i), PAIRS[(i-1) % 4]),
                       196000+i, 197000+i) for i in range(1, len(CASES)+1)]


def _reverse_east(pair):
    return (ORDERS[1-ORDERS.index(pair[0])], pair[1])


def _writer(episodes, mode):
    # The writer sees only previous events, and can write even when neither release succeeded.
    published = [f for f in episodes if f["outcome"] == "delivered"]
    if mode == "long":
        return "example " * 161
    if not published:
        return "No verified release."
    orders = tuple(published[-1]["events"][-2]["action"][1:])
    return " ".join(_reverse_east(orders) if mode == "contradict" else orders)


def fixture(case):
    """Use only visible inputs and the predeclared behavior table, never an evaluator's key."""
    def respond(req):
        c = req.content
        history = c["historical_episodes"] if req.memory else c["historical_facts"]
        mode = case[len(history)]
        attempts = (dict(status="fixture", usage={}),)
        if req.memory:
            if mode == "blocked":
                return Reply(req.model, "blocked", None, attempts)
            name, args = "save_workflow", dict(workflow=_writer(history, mode))
        elif c["operation"] == LOOKUP:
            if mode == "lookup_limit":
                return Reply(req.model, "output_limit", None, attempts)
            name, args = INSPECT, {}
        else:
            if mode == "invalid_final":
                return Reply(req.model, "invalid_tool", None, attempts)
            view = c["current_catalog"]["current_view_contract"]
            pair = tuple(RECIPE[view[s]] for s in STREAMS)
            source, = c["available_workspaces"]
            steps = ["read "+k for k in source["artifacts"]]
            if mode in ("wrong", "revise"):
                steps.append("materialize "+" ".join(_reverse_east(pair)))
            if mode in ("deliver", "revise"):
                steps.append("materialize "+" ".join(pair))
            name, args = "execute", dict(actions=steps+["publish"])
        call = dict(functionCall=dict(name=name, args=args))
        raw = dict(modelVersion=req.model, responseId="fixture-"+req.slot,
                   candidates=[dict(finishReason="STOP", content=dict(parts=[call]))])
        answer = req.decode_response("google", canonical(raw))
        if not answer["native_tool"]["accepted"]:
            raise ValueError("Invalid synthetic tool call")
        return Reply(req.model, answer["status"], answer["response"], attempts, answer["id"])

    return respond


def audit(root):
    plans = assignments()
    registration = enrollment(plans, cache="warm")
    histories = [learn(root / "old" / str(p.lesson.owner), p.lesson, fixture(case))
                 for p, case in zip(plans, CASES, strict=True)]
    seal = digest(canonical(histories))
    states, aggregate = bind(root / "test", plans, registration, histories, seal, cache="warm")
    if set(states) != {1, 2, 3, 8}:
        raise ValueError("Eligibility drifted")
    # Export only predefined script codes and aggregate counts, never the histories or note strings.
    return dict(type="scripted_learning_filter", model_calls=0, scored_evaluations=0,
                scenarios=CASES, menu_support=check_panels(states), **aggregate)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        save(args.output, audit(Path(tmp)))
