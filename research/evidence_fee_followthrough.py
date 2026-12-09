"""Score physical continuation paths at their actual information states."""

from argparse import ArgumentParser
from fractions import Fraction
from pathlib import Path
import json

import evidence_fee_transfer as design

graph, env, build = design.graph, design.env, design.build


def optimal_next(case, profile, events):
    condition = case["conditions"][profile]
    worlds = graph.conditioned_worlds(condition, events)
    return env.optimum(case["actions_by_encoding"], condition["inspection_prices"], worlds)


def decision_gap(case, profile, events, choice, committed_release=None):
    """Expected excess bytes for one legal action at the visited evidence state."""
    condition = case["conditions"][profile]
    prices = condition["inspection_prices"]
    worlds = graph.conditioned_worlds(condition, events)
    actions = case["actions_by_encoding"]
    best, _ = env.optimum(actions, prices, worlds)
    if choice in prices and choice not in {event["sensor"] for event in events}:
        parts = [tuple(world for world in worlds if env.bit_for(world, choice) == bit) for bit in (0, 1)]
        if not all(parts):
            raise ValueError("An unread independent observation must have two possible outcomes")
        actual = prices[choice] + sum(Fraction(len(part), len(worlds)) * env.optimum(actions, prices, part)[0]
                                      for part in parts)
    elif choice == "commit" and committed_release and committed_release["exact"]:
        catalog = env.feasible_costs(actions, worlds)
        actual = sum(catalog[row["alias"]]["descriptor"]["bytes"] for row in committed_release["trace"])
    else:
        return None
    if actual < best:
        raise ValueError("A legal action outperformed the verified graph")
    return actual - best


def reference_followthrough(case, profile, world, first):
    events = [env.observe(case, profile, world, first)]
    supported_states = []
    while True:
        _, policy = optimal_next(case, profile, events)
        if "inspect" not in policy:
            route = [["read", alias] for alias in policy["commit"]] + [["publish"]]
            result = graph.play_commit(case, profile, world, events, route)
            if (not result["exact"] or result["output_sha256"] != case["same_output_sha256"]
                    or decision_gap(case, profile, events, "commit", result) != 0):
                raise ValueError("An oracle release diverged from the physical release or its graph value")
            supported_states.append("commit")
            return result, supported_states

        sensor = policy["inspect"]
        if len(events) != 1 or decision_gap(case, profile, events, sensor) != 0:
            raise ValueError("The graph proposed an invalid or nonminimal later inspection")
        supported_states.append(sensor)
        events.append(env.observe(case, profile, world, sensor))


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    build.ROOT = args.fixture.resolve()
    qualification = build.ROOT / "model-free-proof.json"
    proof = json.loads(qualification.read_bytes())
    checks = []
    for case in proof["qualified_layouts"]:
        for profile in case["conditions"]:
            for world in env.WORLDS:
                for first in env.SENSORS:
                    result, choices = reference_followthrough(case, profile, world, first)
                    stored = case["conditions"][profile]["complete_reference_paths"][first][env.world_name(world)]
                    if (result["total_read_bytes"] != stored["read_bytes"]
                            or [first, *choices[:-1]] != stored["inspections"]):
                        raise ValueError("The conditional oracle differs from the original path")
                    checks.append({"layout": case["layout"], "profile": profile, "first": first,
                                   "world": list(world), "remaining_actions": choices, "read_bytes": stored["read_bytes"]})
    if len(checks) != 64:
        raise ValueError("Every layout, fee, concealed world and possible first read must be covered")
    output = args.output.resolve()
    intended = build.canonical({
        "source_qualification_sha256": build.digest(qualification.read_bytes()),
        "conditional_paths": checks, "physical_model_calls": 0,
    })
    if output.is_file():
        if output.read_bytes() != intended:
            raise ValueError("The existing physical proof differs from the verified paths")
    else:
        with output.open("xb") as stream:
            stream.write(intended)
    print(json.dumps({"conditional_paths_verified": len(checks), "physical_model_calls": 0,
                      "proof_sha256": build.digest(intended)}))


if __name__ == "__main__":
    main()
