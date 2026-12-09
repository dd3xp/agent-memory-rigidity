"""Produce opposite optimal release routes after identical delivered evidence."""

from argparse import ArgumentParser
from pathlib import Path
import json

import feedback_workflow_revision as previous

graph, env = previous.graph, previous.env
build, bundles, overhead = graph.build, graph.bundles, graph.overhead
GAP = 320
FEES = dict(zip(env.SENSORS, (12, 16), strict=True))
WORLD = (True, "150")
PRICE_ARMS = ("wide_lower", "wide_higher")


def price_cases(index):
    name = f"equal-evidence-layout-{index + 1}"
    data = bundles.layout(name, index + 410)
    actions = {fee: overhead.with_read_overhead(name, data["bands"]["original"]["actions"], int(fee))
               for fee in overhead.PRICES}
    wide = actions["150"]["bundle-wide"]
    raw, size = build.read(wide["descriptor"])
    narrow = {label: record for label, record in actions["150"].items() if label != "bundle-wide"}
    narrow_cost, narrow_route = bundles.shortest(narrow)
    extra_free = {**actions["150"], "bundle-wide": {**wide, "descriptor": {**wide["descriptor"], "bytes": 0}}}
    base_cost, with_wide = bundles.shortest(extra_free)
    if "bundle-wide" not in with_wide:
        raise ValueError("Cannot establish a competitive wide route")
    equal_cost_price = narrow_cost - base_cost
    conditions = {
        "inspection_prices": FEES,
        "world_probability_denominator": 16,
        "world_probability_numerators": {env.world_name(w): weight for w, weight in
                                         previous.distribution((3, 1)).items()},
        "observations": {env.world_name(WORLD): {
            sensor: env.write_packet(build.ROOT / "observations" / name / f"{sensor}.json", b"1", fee)
            for sensor, fee in FEES.items()
        }},
    }
    cases = {}
    for label, shift in zip(PRICE_ARMS, (-GAP, GAP), strict=True):
        width = equal_cost_price + shift
        updated = graph.value.price_wide_bundle(name, f"post-evidence-{label}", actions["150"], size - width)
        wide_read, actual_charge = build.read(updated["bundle-wide"]["descriptor"])
        if wide_read != raw or actual_charge != width:
            raise ValueError("The pricing change must preserve the fully valid artifact content")
        trial = {"layout": name, "fixture": data["fixture"], "actions_by_encoding": {**actions, "150": updated},
                 "conditions": {label: conditions}, "same_output_sha256": data["same_output_sha256"]}
        events = [env.observe(trial, label, WORLD, sensor) for sensor in FEES]
        options = {}
        for route_name, path in (("wide", with_wide), ("narrow", narrow_route)):
            played = graph.play_commit(trial, label, WORLD, events, [["read", alias] for alias in path] + [["publish"]])
            if not played["exact"] or played["output_sha256"] != data["same_output_sha256"]:
                raise ValueError("Both route families must produce the original exact release")
            options[route_name] = {"artifact_read_bytes": played["read_bytes"], "path": list(path)}
        best, policy = env.optimum(trial["actions_by_encoding"], FEES, (WORLD,))
        if (options["wide"]["artifact_read_bytes"] - options["narrow"]["artifact_read_bytes"] != shift
                or min(options["wide"]["artifact_read_bytes"], options["narrow"]["artifact_read_bytes"]) != best
                or ("bundle-wide" in policy["commit"]) != (shift < 0)):
            raise ValueError("The graph optimum must switch with the predeclared 320-byte margin")
        if best.denominator != 1:
            raise ValueError("Known world byte charges must be integral")
        trial.update(actual_observations=events, optimal_artifact_read_bytes=int(best),
                     graph_route_options=options, price_delta_to_equal=shift)
        cases[label] = trial
    if cases[PRICE_ARMS[0]]["actual_observations"] != cases[PRICE_ARMS[1]]["actual_observations"]:
        raise ValueError("The chosen price must not change delivered evidence")
    return name, cases


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    build.ROOT = parser.parse_args().output.resolve()
    build.ROOT.mkdir(parents=True, exist_ok=False)
    layouts = dict(price_cases(index) for index in range(4))
    if len({variants["wide_lower"]["same_output_sha256"] for variants in layouts.values()}) != 4:
        raise ValueError("The qualified releases must be distinct")
    proof = build.create(build.ROOT / "model-free-proof.json", {
        "verified_layouts": layouts, "verified_exact_route_paths": 16, "price_gap_bytes": GAP,
        "same_observed_world": list(WORLD), "physical_model_calls": 0,
    })
    print(json.dumps({"layouts": len(layouts), "reference_paths": 16, "model_calls": 0, "proof_sha256": proof["sha256"]}))


if __name__ == "__main__":
    main()
