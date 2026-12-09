"""Qualify and replay separate certificate and encoding reads for build bundles."""

from argparse import ArgumentParser
from fractions import Fraction
from functools import lru_cache
from itertools import product
from pathlib import Path
import json

import bundle_overhead as overhead
from bundle_overhead import build, bundles

SENSORS = ("inspect-certificate", "inspect-encoding")
PRICES = {"certificate-cheap": (4, 16), "encoding-cheap": (16, 4), "both-expensive": (18, 18)}
WORLDS = tuple(product((False, True), overhead.PRICES))


def world_name(world):
    current, fee = world
    return f'{"valid" if current else "stale"}-{fee}'


def bit_for(world, sensor):
    current, fee = world
    return int(current if sensor == SENSORS[0] else fee == "150")


def write_packet(path, raw, size):
    if len(raw) > size:
        raise ValueError("The physical payload exceeds its priced size")
    path.parent.mkdir(parents=True, exist_ok=True)
    wire = raw.ljust(size, b" ")
    with path.open("xb") as stream:
        stream.write(wire)
    return {"path": path.relative_to(build.ROOT).as_posix(), "bytes": size, "sha256": build.digest(wire)}


def stale_counterpart(name, actions, fixture, fee):
    wide = actions["bundle-wide"]
    old, _ = build.read(wide["descriptor"])
    part = wide["covers"][0]
    current, _ = build.read(fixture["components"][part]["source"])
    previous = current[:-1]
    old["source_hashes"][part] = build.digest(build.canonical(previous))
    old["artifact_outputs"][part] = build.compile_component(previous)
    path = build.ROOT / "stale" / name / fee / "bundle-wide.json"
    stale = write_packet(path, build.canonical(old), wide["descriptor"]["bytes"])
    try:
        bundles.read_outputs({**wide, "descriptor": stale}, fixture)
    except ValueError:
        return stale
    raise ValueError("A stale wide bundle passed its real source check")


def feasible_costs(actions, possible_worlds):
    legal = sorted(actions["100"])
    if not all(current for current, _ in possible_worlds):
        legal.remove("bundle-wide")
    priced = {}
    for alias in legal:
        action = actions["100"][alias]
        sizes = [actions[fee][alias]["descriptor"]["bytes"] for _, fee in possible_worlds]
        size = Fraction(sum(sizes), len(sizes))
        priced[alias] = {**action, "descriptor": {**action["descriptor"], "bytes": size}}
    return priced


def optimum(actions, sensor_prices, possible_worlds=WORLDS):
    """Find the minimum expected cost over the worlds consistent with observed bits."""

    @lru_cache(maxsize=None)
    def solve(support):
        minimum, route = bundles.shortest(feasible_costs(actions, support))
        choice = {"commit": list(route)}
        for sensor, fee in sensor_prices.items():
            partition = {bit: tuple(w for w in support if bit_for(w, sensor) == bit) for bit in (0, 1)}
            if not all(partition.values()):
                continue
            children = {bit: solve(matched) for bit, matched in partition.items()}
            cost = fee + sum(Fraction(len(partition[bit]), len(support)) * child[0]
                             for bit, child in children.items())
            if cost < minimum:
                minimum = cost
                choice = {"inspect": sensor, "after": {str(bit): child[1] for bit, child in children.items()}}
        return minimum, choice

    return solve(tuple(possible_worlds))


def observe(case, price, world, sensor):
    condition = case["conditions"][price]
    file = condition["observations"][world_name(world)][sensor]
    bit, charged = build.read(file)
    if type(bit) is not int or bit != bit_for(world, sensor) or charged != condition["inspection_prices"][sensor]:
        raise ValueError("The observed value or byte count differs from the actual file")
    return {"sensor": sensor, "bit": bit, "charged_read_bytes": charged, "file_sha256": file["sha256"]}


def play_route(case, world, events, submitted):
    """Read only authorized artifacts, with an independent exact output check."""
    received = {event["sensor"]: event["bit"] for event in events}
    actual = dict(case["actions_by_encoding"][world[1]])
    if received.get(SENSORS[0]) != 1:
        actual.pop("bundle-wide")
    result = bundles.execute(actual, submitted, case["fixture"])
    receipt = {
        **result,
        "evidence_read_bytes": sum(event["charged_read_bytes"] for event in events),
    }
    receipt["total_read_bytes"] = receipt["evidence_read_bytes"] + result["read_bytes"]
    receipt["commit_excess_expected_bytes"] = None
    if result["exact"]:
        worlds = [w for w in WORLDS if all(bit_for(w, sensor) == bit for sensor, bit in received.items())]
        if world not in worlds:
            raise ValueError("The committed world conflicts with the actual evidence")
        priced = feasible_costs(case["actions_by_encoding"], worlds)
        expected_route = sum(priced[step["alias"]]["descriptor"]["bytes"] for step in result["trace"])
        minimum, _ = bundles.shortest(priced)
        receipt["commit_excess_expected_bytes"] = float(expected_route - minimum)
    return receipt


def layout(index):
    name = f"evidence-order-layout-{index + 1}"
    base = bundles.layout(name, index + 60)
    fixture = base["fixture"]
    source = base["bands"]["original"]["actions"]
    actions = {fee: overhead.with_read_overhead(name, source, int(fee)) for fee in overhead.PRICES}
    stale = {fee: stale_counterpart(name, specs, fixture, fee) for fee, specs in actions.items()}
    case = {"layout": name, "fixture": fixture, "same_output_sha256": base["same_output_sha256"],
            "actions_by_encoding": actions, "stale_wide_by_encoding": stale, "conditions": {}}
    for label, quote in PRICES.items():
        fees = dict(zip(SENSORS, quote, strict=True))
        cost, policy = optimum(actions, fees)
        condition = {"inspection_prices": fees, "observations": {}, "policy": policy,
                     "expected_read_bytes": [cost.numerator, cost.denominator], "replays": {}}
        case["conditions"][label] = condition
        for world in WORLDS:
            key = world_name(world)
            directory = build.ROOT / "observations" / name / label / key
            condition["observations"][key] = {
                sensor: write_packet(directory / f"{sensor}.json",
                                     str(bit_for(world, sensor)).encode("ascii"), fees[sensor])
                for sensor in SENSORS
            }
            branch = policy
            events = []
            while "inspect" in branch:
                event = observe(case, label, world, branch["inspect"])
                events.append(event)
                branch = branch["after"][str(event["bit"])]
            selected = [["read", alias] for alias in branch["commit"]] + [["publish"]]
            result = play_route(case, world, events, selected)
            if (not result["exact"] or result["commit_excess_expected_bytes"] != 0
                    or result["output_sha256"] != case["same_output_sha256"]):
                raise ValueError("The reference policy fails after physical replay")
            condition["replays"][key] = {
                "charged_read_bytes": result["total_read_bytes"], "evidence_bytes": result["evidence_read_bytes"],
                "artifact_reads": len(result["trace"]), "output_sha256": result["output_sha256"],
            }
        if Fraction(sum(r["charged_read_bytes"] for r in condition["replays"].values()), len(WORLDS)) != cost:
            raise ValueError("Expected graph cost differs from the four real paths")
    if (case["conditions"]["certificate-cheap"]["policy"].get("inspect") != SENSORS[0]
            or case["conditions"]["encoding-cheap"]["policy"].get("inspect") != SENSORS[1]
            or "commit" not in case["conditions"]["both-expensive"]["policy"]):
        raise ValueError("The priced policies must reverse acquisition order and selection")
    return case


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    build.ROOT = parser.parse_args().output.resolve()
    build.ROOT.mkdir(parents=True, exist_ok=False)
    rows = [layout(index) for index in range(4)]
    if len({row["same_output_sha256"] for row in rows}) != len(rows):
        raise ValueError("Expected four distinct held-out releases")
    proof = build.create(build.ROOT / "model-free-proof.json", {
        "verified_layouts": rows, "physical_model_calls": 0, "status": "verified_model_free",
    })
    print(json.dumps({"layouts": len(rows), "physical_policy_paths": len(rows) * len(PRICES) * len(WORLDS),
                      "physical_model_calls": 0, "proof_sha256": proof["sha256"]}))


if __name__ == "__main__":
    main()