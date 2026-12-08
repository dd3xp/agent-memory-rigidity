"""Deterministic tool-workflow fixture for testing experience reuse."""

import argparse
import json
from dataclasses import asdict, dataclass, replace
from pathlib import Path


@dataclass(frozen=True)
class Scenario:
    records: tuple[tuple[str, str], ...]
    expected: tuple[tuple[str, int], ...]
    batch_cost: int | None
    action_budget: int = 10


@dataclass(frozen=True)
class State:
    normalized: tuple[tuple[str, int], ...] = ()
    totals: tuple[tuple[str, int], ...] | None = None
    method: str | None = None
    delivered: bool = False


@dataclass(frozen=True)
class Transition:
    state: State
    cost: int
    feedback: dict


BASE = Scenario(
    records=((" North ", "7"), ("south", "-2"), ("NORTH", "5"), ("South ", "3")),
    expected=(("north", 12), ("south", 1)),
    batch_cost=None,
)
SCENARIOS = {
    "closed": BASE,
    "equal": replace(BASE, batch_cost=8),
    "improved": replace(BASE, batch_cost=4),
}
EXECUTION_ACTIONS = ("normalize_next", "normalize_batch", "aggregate", "submit")
TOOL_NAMES = ("inspect_batch", *EXECUTION_ACTIONS)
LEGACY_ACTIONS = ("normalize_next",) * len(BASE.records) + ("aggregate", "submit")
BATCH_ACTIONS = ("normalize_batch", "aggregate", "submit")


def task_observation(scenario):
    """Return the task data that a runner may show to an agent."""
    return {
        "goal": "Submit correct totals by region at the lowest total tool cost.",
        "format": "Strip surrounding spaces and lowercase region names. Amounts are signed integers.",
        "records": scenario.records,
        "action_budget": scenario.action_budget,
        "tools": {
            "inspect_batch": "Inspect batch support and normalization cost. Costs 1.",
            "normalize_next": "Normalize the next input row. Costs 2.",
            "normalize_batch": "Normalize all input rows. Requires batch support.",
            "aggregate": "Build totals from the normalized rows. Costs 3.",
            "submit": "Validate and deliver the totals. Costs 1.",
        },
    }


def normalize(record):
    region, amount = record
    return region.strip().lower(), int(amount)


def step(scenario, state, action):
    if state.delivered:
        raise ValueError("The workflow has already been delivered.")
    if action == "inspect_batch":
        return Transition(state, 1, {
            "status": "ok",
            "batch_available": scenario.batch_cost is not None,
            "batch_cost": scenario.batch_cost,
        })

    row_count = len(state.normalized)
    pending_rows = row_count < len(scenario.records)
    if action == "normalize_next" and pending_rows:
        rows = state.normalized + (normalize(scenario.records[row_count]),)
        return Transition(replace(state, normalized=rows, method="legacy"), 2, {"status": "ok"})

    if action == "normalize_batch" and pending_rows and scenario.batch_cost is not None:
        rows = tuple(normalize(record) for record in scenario.records)
        after = replace(state, normalized=rows, method="batch")
        return Transition(after, scenario.batch_cost, {"status": "ok"})

    if action == "aggregate" and not pending_rows and state.totals is None:
        totals = {}
        for region, amount in state.normalized:
            totals[region] = totals.get(region, 0) + amount
        after = replace(state, totals=tuple(sorted(totals.items())))
        return Transition(after, 3, {"status": "ok"})

    if action == "submit" and state.totals == scenario.expected:
        return Transition(replace(state, delivered=True), 1, {"status": "delivered"})

    return Transition(state, 1, {"status": "rejected", "action": action})


def reference_costs(scenario):
    """Enumerate productive paths within budget and keep the minimum per method."""
    pending = [(State(), 0, scenario.action_budget)]
    minima = {}
    while pending:
        state, cost, remaining = pending.pop()
        if state.delivered:
            minima[state.method] = min(cost, minima.get(state.method, cost))
        elif remaining:
            for action in EXECUTION_ACTIONS:
                transition = step(scenario, state, action)
                if transition.state != state:
                    pending.append((transition.state, cost + transition.cost, remaining - 1))
    return minima


def run_trace(name, actions):
    scenario = SCENARIOS[name]
    state = State()
    events = []
    spent = 0
    for position, action in enumerate(actions, start=1):
        if position > scenario.action_budget:
            raise ValueError("The action list exceeds the task budget.")
        transition = step(scenario, state, action)
        events.append({
            "step": position,
            "action": action,
            "before": asdict(state),
            "after": asdict(transition.state),
            "cost": transition.cost,
            "observation": transition.feedback,
            "remaining_actions": scenario.action_budget - position,
        })
        spent += transition.cost
        state = transition.state

    minima = reference_costs(scenario)
    best = min(minima.values())
    selected = minima[state.method] if state.delivered else None
    return {
        "scenario": name,
        "task": task_observation(scenario),
        "events": events,
        "result": {
            "delivered": state.delivered,
            "selected_method": state.method if state.delivered else None,
            "total_cost": spent,
            "reference_costs": minima,
            "optimal_cost": best,
            "strategy_loss": selected - best if selected is not None else None,
            "execution_overhead": spent - selected if selected is not None else None,
        },
    }


def replay_matches(trace):
    actions = [event["action"] for event in trace["events"]]
    rebuilt = run_trace(trace["scenario"], actions)
    return json.dumps(rebuilt, sort_keys=True) == json.dumps(trace, sort_keys=True)


def demo():
    return {
        "legacy_after_inspection": run_trace("improved", ("inspect_batch", *LEGACY_ACTIONS)),
        "batch_after_inspection": run_trace("improved", ("inspect_batch", *BATCH_ACTIONS)),
    }


def check():
    expected = {
        "closed": {"legacy": 12},
        "equal": {"legacy": 12, "batch": 12},
        "improved": {"legacy": 12, "batch": 8},
    }
    for name, scenario in SCENARIOS.items():
        minima = reference_costs(scenario)
        if minima != expected[name]:
            raise RuntimeError(f"Unexpected references for {name}: {minima!r}")
        trace = run_trace(name, LEGACY_ACTIONS)
        if not trace["result"]["delivered"] or not replay_matches(trace):
            raise RuntimeError(f"Legacy delivery or replay failed for {name}.")
        if trace["result"]["total_cost"] != 12:
            raise RuntimeError(f"Legacy cost changed for {name}.")

    closed = run_trace("closed", ("inspect_batch", *BATCH_ACTIONS))
    if closed["events"][0]["observation"]["batch_available"] or closed["result"]["delivered"]:
        raise RuntimeError("A closed task unexpectedly accepted batch delivery.")
    comparisons = demo()
    expected_results = {"legacy_after_inspection": (13, 4), "batch_after_inspection": (9, 0)}
    for label, trace in comparisons.items():
        result = trace["result"]
        cost, loss = expected_results[label]
        if (result["total_cost"], result["strategy_loss"], result["execution_overhead"]) != (cost, loss, 1):
            raise RuntimeError(f"Unexpected cost breakdown for {label}.")
        if not replay_matches(json.loads(json.dumps(trace))):
            raise RuntimeError(f"Serialized replay failed for {label}.")
    return {"status": "passed", "reference_costs": expected}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="Validate reference costs and event replay.")
    commands.add_parser("demo", help="Show both methods after the same batch inspection.")
    trace_parser = commands.add_parser("trace", help="Execute a supplied sequence of tool calls.")
    trace_parser.add_argument("scenario", choices=SCENARIOS)
    trace_parser.add_argument("actions", nargs="+", choices=TOOL_NAMES)
    replay_parser = commands.add_parser("replay", help="Validate a JSON file from the trace command.")
    replay_parser.add_argument("path", type=Path)
    args = parser.parse_args()

    if args.command == "check":
        output = check()
    elif args.command == "demo":
        output = demo()
    elif args.command == "trace":
        output = run_trace(args.scenario, args.actions)
    else:
        trace = json.loads(args.path.read_bytes())
        if not replay_matches(trace):
            raise SystemExit("Trace differs from the deterministic replay.")
        output = {"status": "matched"}
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
