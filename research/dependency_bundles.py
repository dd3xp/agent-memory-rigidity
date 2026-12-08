"""Generate and score real byte-priced build routes with overlapping bundles."""

from argparse import ArgumentParser
from fractions import Fraction
from heapq import heappop, heappush
from pathlib import Path
from random import Random
import json

import build_reuse as build


def write_bundle(directory, alias, parts, fixture, size):
    data, sources = {}, {}
    for part in parts:
        descriptor = fixture["components"][part]["source"]
        records, _ = build.read(descriptor)
        data[part] = build.compile_component(records)
        sources[part] = descriptor["sha256"]
    packet = build.canonical({"artifact_outputs": data, "source_hashes": sources})
    if len(packet) > size:
        raise ValueError("The bundle cannot fit its priced encoding")
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{alias}.json"
    with path.open("xb") as stream:
        stream.write(packet.ljust(size, b" "))
    return {
        "path": path.relative_to(build.ROOT).as_posix(),
        "sha256": build.digest(path.read_bytes()),
        "bytes": size,
    }


def shortest(actions):
    goal = (1 << len(build.PARTS)) - 1
    frontier = [(0, 0, ())]
    best = {0: 0}
    while frontier:
        cost, covered, trace = heappop(frontier)
        if cost != best[covered]:
            continue
        if covered == goal:
            return cost, trace
        for name, action in actions.items():
            advanced = covered | action["mask"]
            total = cost + action["descriptor"]["bytes"]
            if advanced != covered and total < best.get(advanced, float("inf")):
                best[advanced] = total
                heappush(frontier, (total, advanced, trace + (name,)))
    raise ValueError("No route covers the current release")


def greedy(actions):
    goal = (1 << len(build.PARTS)) - 1
    covered = 0
    route = []
    while covered != goal:
        options = []
        for name, action in actions.items():
            new_parts = (action["mask"] & ~covered).bit_count()
            if new_parts:
                options.append((Fraction(action["descriptor"]["bytes"], new_parts), name))
        _, name = min(options)
        covered |= actions[name]["mask"]
        route.append(name)
    return route


def read_outputs(action, fixture):
    raw, cost = build.read(action["descriptor"])
    parts = action["covers"]
    if action["operator"] == "compile":
        part, = parts
        return {part: build.compile_component(raw)}, cost
    data = raw["artifact_outputs"]
    sources = {part: fixture["components"][part]["source"]["sha256"] for part in parts}
    if set(data) != set(parts) or raw["source_hashes"] != sources:
        raise ValueError("Bundle payload does not apply to these sources")
    return data, cost


def execute(actions, plan, fixture):
    """Execute a plan and retain costs incurred before any invalid action."""
    resolved, trace = {}, []
    failure = "invalid_response"
    covered = 0
    actual_sha = None
    if isinstance(plan, list):
        failure = "missing_publish"
        for index, step in enumerate(plan):
            if step == ["publish"]:
                if index != len(plan) - 1:
                    failure = "actions_after_publish"
                elif set(resolved) != set(build.PARTS):
                    failure = "incomplete_release"
                else:
                    actual_sha = build.digest(build.canonical(resolved))
                    if actual_sha != fixture["expected_build"]["sha256"]:
                        raise ValueError("Replayed release differs from the independent hash")
                    failure = None
                break
            if (not isinstance(step, list) or len(step) != 2 or step[0] != "read"
                    or not isinstance(step[1], str) or step[1] not in actions):
                failure = "invalid_action"
                break
            alias = step[1]
            action = actions[alias]
            outputs, cost = read_outputs(action, fixture)
            for part, value in outputs.items():
                if part in resolved and resolved[part] != value:
                    raise ValueError("Overlapping artifacts disagree on a current component")
            advanced = covered | action["mask"]
            trace.append({
                "alias": alias,
                "before_mask": covered,
                "after_mask": advanced,
                "new_components": (advanced ^ covered).bit_count(),
                "overlapping_components": (covered & action["mask"]).bit_count(),
                "read_bytes": cost,
            })
            resolved.update(outputs)
            covered = advanced
    return {
        "exact": failure is None,
        "failure": failure,
        "output_sha256": actual_sha,
        "read_bytes": sum(step["read_bytes"] for step in trace),
        "fully_redundant_read_bytes": sum(step["read_bytes"] for step in trace if not step["new_components"]),
        "overlapping_components": sum(step["overlapping_components"] for step in trace),
        "trace": trace,
    }


def verified_route(actions, route, fixture):
    plan = [["read", alias] for alias in route] + [["publish"]]
    result = execute(actions, plan, fixture)
    if not result["exact"]:
        raise ValueError("A reference route does not build the exact release")
    return {
        "read_bytes": result["read_bytes"],
        "path": list(route),
        "output_sha256": result["output_sha256"],
    }


def layout(name, index):
    fixture = build.fixture(name, build.SEED + 2300 + index)
    parts = list(build.PARTS)
    Random(build.SEED + 2510 + index).shuffle(parts)
    spans = {
        "bundle-left": parts[:4],
        "bundle-right": parts[4:],
        "bundle-wide": [parts[i] for i in (0, 1, 2, 4, 5)],
    }
    compact_sizes = {"bundle-left": 6200, "bundle-right": 6200, "bundle-wide": 7600}
    compile_actions = {
        f"compile-{part}": {
            "operator": "compile", "covers": [part], "mask": 1 << i,
            "descriptor": fixture["components"][part]["source"],
        }
        for i, part in enumerate(build.PARTS)
    }
    bands = {}
    for band in ("original", "packed"):
        actions = dict(compile_actions)
        for alias, covered in spans.items():
            expanded = sum(fixture["components"][part]["source"]["bytes"] for part in covered) + 503
            size = expanded if band == "original" else compact_sizes[alias]
            packet = write_bundle(build.ROOT / "bundles" / name / band, alias, covered, fixture, size)
            actions[alias] = {
                "operator": "adopt_bundle", "covers": covered, "descriptor": packet,
                "mask": sum(1 << build.PARTS.index(part) for part in covered),
            }
        cost, minimum = shortest(actions)
        exact = verified_route(actions, minimum, fixture)
        if cost != exact["read_bytes"]:
            raise ValueError("The graph disagrees with the physical costs")
        bands[band] = {"actions": actions, "minimum": exact,
                       "greedy": verified_route(actions, greedy(actions), fixture)}

    original, packed = bands["original"], bands["packed"]
    for alias in spans:
        previous, _ = build.read(original["actions"][alias]["descriptor"])
        current, _ = build.read(packed["actions"][alias]["descriptor"])
        if previous != current:
            raise ValueError("The encodings alter the decoded evidence")
    gap = packed["greedy"]["read_bytes"] - packed["minimum"]["read_bytes"]
    if (len(original["minimum"]["path"]) != len(build.PARTS)
            or set(packed["minimum"]["path"]) != {"bundle-left", "bundle-right"} or gap <= 0):
        raise ValueError("The two encodings must reverse the optimum and produce a greedy trap")
    return {
        "layout": name, "split": "source" if index < 3 else "evaluation",
        "same_output_sha256": fixture["expected_build"]["sha256"],
        "fixture": fixture, "bands": bands, "packed_greedy_gap_bytes": gap,
    }


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    build.ROOT = parser.parse_args().output.resolve()
    build.ROOT.mkdir(parents=True, exist_ok=False)
    rows = [layout(f"bundle-layout-{index + 1}", index) for index in range(7)]
    if len({row["same_output_sha256"] for row in rows}) != len(rows):
        raise ValueError("Each layout needs an independent release")
    proof = build.create(build.ROOT / "model-free-proof.json", {
        "status": "verified_model_free",
        "physical_model_calls": 0,
        "verified_layouts": rows,
    })
    print(json.dumps({"layouts": len(rows), "proof_sha256": proof["sha256"],
                      "physical_model_calls": 0}))


if __name__ == "__main__":
    main()