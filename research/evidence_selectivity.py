"""Make the more expensive inspection optimal by changing what it can rule out."""

from argparse import ArgumentParser
from fractions import Fraction
from pathlib import Path
import json

import evidence_value as value

env, build, overhead, bundles = value.env, value.build, value.overhead, value.bundles
QUOTES = dict(zip(env.SENSORS, (12, 16), strict=True))
PROFILES = {"certificate_rare_positive": (1, 4), "encoding_rare_positive": (4, 1)}


def ratio(x):
    return [x.numerator, x.denominator]


def support(current_numerator, high_encoding_numerator):
    weights = {}
    for world in env.WORLDS:
        current, fee = world
        weights[world] = ((current_numerator if current else 5 - current_numerator)
                          * (high_encoding_numerator if fee == "150" else 5 - high_encoding_numerator))
    if sum(weights.values()) != 25 or weights[(True, "150")] != 4 or any(x <= 0 for x in weights.values()):
        raise ValueError("Both profiles must preserve a positive weighted support and the same joint chance")
    return weights


def candidate_costs(actions, distribution):
    no_observation, _ = bundles.shortest(env.feasible_costs(actions, distribution))
    costs = {"commit": no_observation}
    for sensor, price in QUOTES.items():
        partitions = [tuple(w for w in distribution if env.bit_for(w, sensor) == bit) for bit in (0, 1)]
        costs[sensor] = price + sum(Fraction(len(worlds), len(distribution)) *
                                    env.optimum(actions, QUOTES, worlds)[0] for worlds in partitions)
    return costs


def witness(case, profile, weights):
    repeated = tuple(w for w, amount in weights.items() for _ in range(amount))
    expected, policy = env.optimum(case["actions_by_encoding"], QUOTES, repeated)
    alternatives = candidate_costs(case["actions_by_encoding"], repeated)
    first = policy["inspect"]
    if expected != alternatives[first] or any(cost <= expected for label, cost in alternatives.items() if label != first):
        raise ValueError("The optimal first read is not a unique expected-cost choice")
    condition = {
        "inspection_prices": QUOTES, "world_probability_numerators": {env.world_name(w): n for w, n in weights.items()},
        "world_probability_denominator": len(repeated), "policy": policy, "observations": {}, "replays": {},
        "expected_bytes_by_first_action": {label: ratio(cost) for label, cost in alternatives.items()},
        "expected_byte_gap_to_other_read": ratio(min(cost for k, cost in alternatives.items() if k in QUOTES and k != first)
                                               - expected),
    }
    case["conditions"][profile] = condition
    weighted_cost = 0
    for world, weight in weights.items():
        name = env.world_name(world)
        condition["observations"][name] = {
            sensor: env.write_packet(build.ROOT / "observations" / case["layout"] / profile / name / f"{sensor}.json",
                                     str(env.bit_for(world, sensor)).encode("ascii"), price)
            for sensor, price in QUOTES.items()
        }
        path, evidence = policy, []
        while "inspect" in path:
            event = env.observe(case, profile, world, path["inspect"])
            evidence.append(event)
            path = path["after"][str(event["bit"])]
        actions = [["read", alias] for alias in path["commit"]] + [["publish"]]
        route = env.play_route(case, world, evidence, actions)
        used = any(step["alias"] == "bundle-wide" for step in route["trace"])
        if (not route["exact"] or route["output_sha256"] != case["same_output_sha256"]
                or used and (len(evidence) != 2 or any(not event["bit"] for event in evidence))):
            raise ValueError("A weighted reference route was unlawful, unobserved or inexact")
        weighted_cost += route["total_read_bytes"] * weight
        condition["replays"][name] = {"actual_read_bytes": route["total_read_bytes"],
                                      "read_actions": [event["sensor"] for event in evidence],
                                      "used_wide": used, "output_sha256": route["output_sha256"]}
    if Fraction(weighted_cost, len(repeated)) != expected:
        raise ValueError("The two-bit physical trajectory accounting differs")


def fresh_layout(index):
    name = f"evidence-selectivity-layout-{index + 1}"
    base = bundles.layout(name, index + 140)
    source = base["bands"]["original"]["actions"]
    priced = {fee: overhead.with_read_overhead(name, source, int(fee)) for fee in overhead.PRICES}
    priced["150"] = value.price_wide_bundle(name, "fixed_large_gain", priced["150"], 2400)
    case = {"layout": name, "fixture": base["fixture"], "same_output_sha256": base["same_output_sha256"],
            "actions_by_encoding": priced, "conditions": {}, "stale_wide_by_encoding": {
                fee: env.stale_counterpart(name, choices, base["fixture"], fee)
                for fee, choices in priced.items()
            }}
    for profile, weights in PROFILES.items():
        witness(case, profile, support(*weights))
    left, right = (case["conditions"][profile] for profile in PROFILES)
    if (left["policy"]["inspect"], right["policy"]["inspect"]) != env.SENSORS:
        raise ValueError("The optimal first read must change without changing its price")
    for world in env.WORLDS:
        name = env.world_name(world)
        for sensor in env.SENSORS:
            a, b = (cond["observations"][name][sensor] for cond in (left, right))
            if a["bytes"] != b["bytes"] or a["sha256"] != b["sha256"]:
                raise ValueError("The prior change altered an actual observation")
    return case


def conditioned_worlds(condition, observations=()):
    """Repeat each legal world by its integer weight and restrict it to the delivered bits."""
    matching = dict((event["sensor"], event["bit"]) for event in observations)
    if len(matching) != len(observations):
        raise ValueError("A repeated observation cannot define a belief state")
    weights = condition["world_probability_numerators"]
    if set(weights) != {env.world_name(w) for w in env.WORLDS} or sum(weights.values()) != condition["world_probability_denominator"]:
        raise ValueError("Invalid distribution over actual worlds")
    worlds = [w for w in env.WORLDS
              for _ in range(weights[env.world_name(w)])
              if all(env.bit_for(w, k) == bit for k, bit in matching.items())]
    if not worlds:
        raise ValueError("The real observations rule out every possible world")
    return worlds


def play_commit(case, profile, world, observations, plan):
    """Replay the files in the actual world and score expected route excess under the prior."""
    condition = case["conditions"][profile]
    support = conditioned_worlds(condition, observations)
    if world not in support:
        raise ValueError("The true test world is inconsistent with the delivered evidence")
    result = env.play_route(case, world, observations, plan)
    if result["exact"]:
        priced = env.feasible_costs(case["actions_by_encoding"], support)
        expected = sum(priced[step["alias"]]["descriptor"]["bytes"] for step in result["trace"])
        minimum, _ = bundles.shortest(priced)
        result["commit_excess_expected_bytes"] = float(expected - minimum)
    return result


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    build.ROOT = parser.parse_args().output.resolve()
    build.ROOT.mkdir(parents=True, exist_ok=False)
    layouts = [fresh_layout(index) for index in range(4)]
    if len({row["same_output_sha256"] for row in layouts}) != len(layouts):
        raise ValueError("Expected four independent builds")
    proof = build.create(build.ROOT / "model-free-proof.json", {
        "physical_model_calls": 0, "verified_layouts": layouts,
        "inspection_prices": QUOTES, "joint_chance_of_both_favorable": [4, 25],
    })
    print(json.dumps({"verified_layouts": len(layouts), "reference_paths": len(layouts) * 8,
                      "physical_model_calls": 0, "proof_sha256": proof["sha256"]}))


if __name__ == "__main__":
    main()
