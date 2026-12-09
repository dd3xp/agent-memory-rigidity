"""Reproduce higher evidence value without altering the optimal inspection tree."""

from argparse import ArgumentParser
from fractions import Fraction
from pathlib import Path
import json

import evidence_order as env

overhead, bundles, build = env.overhead, env.bundles, env.build
PRICES = ("certificate-cheap", "encoding-cheap")
DISCOUNTS = {"near_threshold": 0, "larger_saving": 2400}


def equal_policy(left, right):
    if "commit" in left:
        return "commit" in right and set(left["commit"]) == set(right["commit"])
    return (left["inspect"] == right.get("inspect") and left["after"].keys() == right["after"].keys()
            and all(equal_policy(path, right["after"][bit]) for bit, path in left["after"].items()))


def price_wide_bundle(name, level, catalog, discount):
    if not discount:
        return dict(catalog)
    wide = catalog["bundle-wide"]
    raw, size = build.read(wide["descriptor"])
    path = build.ROOT / "repriced" / name / level / "wide.json"
    descriptor = env.write_packet(path, build.canonical(raw), size - discount)
    if build.read(descriptor)[0] != raw:
        raise ValueError("A smaller file must decode to the same bundle")
    return {**catalog, "bundle-wide": {**wide, "descriptor": descriptor}}


def reference_policy(case, level, price):
    actions = case["actions_by_encoding"]
    fees = dict(zip(env.SENSORS, env.PRICES[price], strict=True))
    expected, policy = env.optimum(actions, fees)
    receipt = {"inspection_prices": fees, "observations": {}, "replays": {}, "policy": policy}
    case["conditions"][price] = receipt
    for world in env.WORLDS:
        label = env.world_name(world)
        directory = build.ROOT / "observations" / case["layout"] / level / price / label
        receipt["observations"][label] = {
            sensor: env.write_packet(directory / f"{sensor}.json",
                                     str(env.bit_for(world, sensor)).encode("ascii"), size)
            for sensor, size in fees.items()
        }
        node, events = policy, []
        while "inspect" in node:
            event = env.observe(case, price, world, node["inspect"])
            events.append(event)
            node = node["after"][str(event["bit"])]
        route = [["read", alias] for alias in node["commit"]] + [["publish"]]
        result = env.play_route(case, world, events, route)
        if not result["exact"] or result["output_sha256"] != case["same_output_sha256"]:
            raise ValueError("The outcome bytes differ")
        receipt["replays"][label] = {
            "charged_read_bytes": result["total_read_bytes"],
            "read_certificates_and_encoding": [event["sensor"] for event in events],
            "used_wide": any(step["alias"] == "bundle-wide" for step in result["trace"]),
        }

    actual = Fraction(sum(row["charged_read_bytes"] for row in receipt["replays"].values()), len(env.WORLDS))
    safe_compile = Fraction(sum(sum(action["descriptor"]["bytes"] for alias, action in actions[fee].items()
                                   if alias.startswith("compile-")) for _, fee in env.WORLDS), len(env.WORLDS))
    if actual != expected:
        raise ValueError("The measured paths and the expected graph cost disagree")
    saved = safe_compile - expected
    receipt["expected_advantage_vs_safe_commit"] = [saved.numerator, saved.denominator]


def layout(index):
    name = f"evidence-value-layout-{index + 1}"
    base = bundles.layout(name, index + 90)
    source = base["bands"]["original"]["actions"]
    original = {fee: overhead.with_read_overhead(name, source, int(fee)) for fee in overhead.PRICES}
    arms = {}
    for level, discount in DISCOUNTS.items():
        actions = {"100": original["100"], "150": price_wide_bundle(name, level, original["150"], discount)}
        case = {"layout": name, "actions_by_encoding": actions, "fixture": base["fixture"],
                "same_output_sha256": base["same_output_sha256"], "conditions": {},
                "stale_wide_by_encoding": {
                    fee: env.stale_counterpart(f"{name}/{level}", ops, base["fixture"], fee)
                    for fee, ops in actions.items()
                }}
        for price in PRICES:
            reference_policy(case, level, price)
        arms[level] = case

    low, high = (arms[key] for key in DISCOUNTS)
    for fee in overhead.PRICES:
        left, right = (case["actions_by_encoding"][fee] for case in (low, high))
        for alias, action in left.items():
            if fee == "150" and alias == "bundle-wide":
                a, b = action["descriptor"], right[alias]["descriptor"]
                if a["bytes"] - b["bytes"] != 2400 or build.read(a)[0] != build.read(b)[0]:
                    raise ValueError("The price change differs from the fixed intervention")
            elif action != right[alias]:
                raise ValueError("Another file changed between value conditions")
    for price in PRICES:
        a, b = (case["conditions"][price] for case in (low, high))
        if (not equal_policy(a["policy"], b["policy"])
                or a["expected_advantage_vs_safe_commit"] != [49, 4]
                or b["expected_advantage_vs_safe_commit"] != [2449, 4]):
            raise ValueError("Evidence value should change with the same reference decisions")
    return {"layout": name, "benefits": arms}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    build.ROOT = parser.parse_args().output.resolve()
    build.ROOT.mkdir(parents=True, exist_ok=False)
    rows = [layout(index) for index in range(4)]
    proof = build.create(build.ROOT / "model-free-proof.json", {
        "verified_layouts": rows, "physical_model_calls": 0, "discount_bytes_by_arm": DISCOUNTS,
    })
    print(json.dumps({"verified_layouts": len(rows), "replayed_paths": len(rows)*16,
                      "physical_model_calls": 0, "proof_sha256": proof["sha256"]}))


if __name__ == "__main__":
    main()