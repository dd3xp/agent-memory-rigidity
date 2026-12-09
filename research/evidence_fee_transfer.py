"""Qualify a fixed-prior fee change against complete physical reference paths."""

from argparse import ArgumentParser
from fractions import Fraction
from pathlib import Path
import json

import feedback_workflow_revision as previous
import first_cost_table as tables

graph = previous.graph
env, build, overhead, bundles = previous.env, previous.build, previous.overhead, previous.bundles
WEIGHTS = previous.distribution(previous.PROFILES["encoding_rare_positive"])
WORLDS = tuple(world for world, weight in WEIGHTS.items() for _ in range(weight))
FEE_SCHEDULES = {
    "lower_certificate_fee": dict(zip(env.SENSORS, (4, 24), strict=True)),
    "higher_certificate_fee": dict(zip(env.SENSORS, (10, 18), strict=True)),
}


def after_read(actions, quotes, sensor):
    return {
        bit: env.optimum(actions, quotes, tuple(w for w in WORLDS if env.bit_for(w, sensor) == bit))
        for bit in (0, 1)
    }


def replay(case, schedule, world, branch):
    events = []
    while "inspect" in branch:
        event = env.observe(case, schedule, world, branch["inspect"])
        events.append(event)
        branch = branch["after"][str(event["bit"])]
    executed = env.play_route(case, world, events, [["read", alias] for alias in branch["commit"]] + [["publish"]])
    if not executed["exact"] or executed["output_sha256"] != case["same_output_sha256"]:
        raise ValueError("A candidate path cannot complete the same release")
    return {"read_bytes": executed["total_read_bytes"], "inspections": [row["sensor"] for row in events],
            "output_sha256": executed["output_sha256"]}


def quote(case, schedule, fees):
    actions = case["actions_by_encoding"]
    directory = build.ROOT / "observations" / case["layout"] / schedule
    condition = case["conditions"][schedule] = {
        "inspection_prices": fees,
        "world_probability_denominator": len(WORLDS),
        "world_probability_numerators": {env.world_name(world): weight for world, weight in WEIGHTS.items()},
        "observations": {
            env.world_name(world): {
                sensor: env.write_packet(directory / env.world_name(world) / f"{sensor}.json",
                                         str(env.bit_for(world, sensor)).encode("ascii"), price)
                for sensor, price in fees.items()}
            for world in WEIGHTS
        },
    }
    commit_cost, route = bundles.shortest(env.feasible_costs(actions, WORLDS))
    candidates = {"commit": {"expected": commit_cost, "policy": {"commit": list(route)}}}
    for sensor, fee in fees.items():
        children = after_read(actions, fees, sensor)
        expected = fee + sum(Fraction(sum(env.bit_for(w, sensor) == bit for w in WORLDS), len(WORLDS)) * result[0]
                             for bit, result in children.items())
        candidates[sensor] = {"expected": expected, "policy": {
            "inspect": sensor, "after": {str(bit): result[1] for bit, result in children.items()},
        }}
    best, minimum = env.optimum(actions, fees, WORLDS)
    first = minimum["inspect"]
    other = next(sensor for sensor in fees if sensor != first)
    if (candidates[first]["expected"] != best or candidates[other]["expected"] - best != 3
            or candidates["commit"]["expected"] <= best):
        raise ValueError("The fee contrast must reverse two unique choices by equal margins")
    condition.update(policy=minimum, expected_bytes_by_first_action={
        choice: graph.ratio(row["expected"]) for choice, row in candidates.items()},
        expected_byte_gap_to_other_read=[3, 1])
    for choice, candidate in candidates.items():
        paths = {env.world_name(world): replay(case, schedule, world, candidate["policy"]) for world in WEIGHTS}
        cost = Fraction(sum(paths[env.world_name(world)]["read_bytes"] * weight for world, weight in WEIGHTS.items()),
                        len(WORLDS))
        if cost != candidate["expected"]:
            raise ValueError("The expected cost differs from the replay over actual packet bytes")
        condition.setdefault("complete_reference_paths", {})[choice] = paths

    payload = {"first_actions": [
        {"action": label, "immediate_inspection_charge_bytes": fees.get(label, 0)}
        for label in (*env.SENSORS, "commit")
    ]}
    path = build.ROOT / "cost_tables" / case["layout"] / schedule / "direct_costs.json"
    report = env.write_packet(path, build.canonical(payload), tables.REPORT_BYTES)
    if build.read(report) != (payload, tables.REPORT_BYTES):
        raise ValueError("A fixed-price cost table differs from the physically delivered evidence")
    return {"reports": {"direct_costs": report}, "inspection_reference": first,
            "available_in_every_actual_world": True, "fixed_predecision_read_bytes": tables.REPORT_BYTES}


def layout(index):
    name = f"fixed-fee-layout-{index + 1}"
    data = bundles.layout(name, index + 310)
    old = data["bands"]["original"]["actions"]
    priced = {fee: overhead.with_read_overhead(name, old, int(fee)) for fee in overhead.PRICES}
    priced["150"] = graph.value.price_wide_bundle(name, "equal_margin_fee_transfer", priced["150"], 2400)
    case = {"layout": name, "fixture": data["fixture"], "same_output_sha256": data["same_output_sha256"],
            "actions_by_encoding": priced, "conditions": {}, "stale_wide_by_encoding": {
                fee: env.stale_counterpart(name, actions, data["fixture"], fee) for fee, actions in priced.items()
            }}
    case["first_cost_table_by_profile"] = {label: quote(case, label, fees) for label, fees in FEE_SCHEDULES.items()}
    choices = tuple(c["policy"]["inspect"] for c in case["conditions"].values())
    if choices != env.SENSORS or {sum(fees.values()) for fees in FEE_SCHEDULES.values()} != {28}:
        raise ValueError("Both contexts must spend the same total of 28 bytes for both inspections")
    return case


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    build.ROOT = parser.parse_args().output.resolve()
    build.ROOT.mkdir(parents=True, exist_ok=False)
    layouts = [layout(index) for index in range(4)]
    if len({case["same_output_sha256"] for case in layouts}) != 4:
        raise ValueError("The held-out releases must be distinct")
    proof = build.create(build.ROOT / "model-free-proof.json", {
        "physical_model_calls": 0, "qualified_layouts": layouts,
        "policy_margin_bytes": 3, "complete_legal_reference_paths": 96, "fee_schedules": FEE_SCHEDULES,
    })
    print(json.dumps({"layouts": len(layouts), "complete_reference_paths": 96, "model_calls": 0,
                      "proof_sha256": proof["sha256"]}))


if __name__ == "__main__":
    main()
