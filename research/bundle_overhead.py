"""Reproduce and score build routes under two verified per-file byte prices."""

from argparse import ArgumentParser
from itertools import combinations
from pathlib import Path
import json

import dependency_bundles as bundles

build = bundles.build
PRICES = ("100", "150")


def with_read_overhead(name, actions, overhead):
    priced = {}
    for alias, action in actions.items():
        descriptor = action["descriptor"]
        raw = (build.ROOT / descriptor["path"]).read_bytes()
        if len(raw) != descriptor["bytes"] or build.digest(raw) != descriptor["sha256"]:
            raise ValueError("An input artifact differs from its descriptor")
        wire = raw + b" " * overhead
        path = build.ROOT / "framed" / name / str(overhead) / f"{alias}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as handle:
            handle.write(wire)
        framed = {"path": path.relative_to(build.ROOT).as_posix(),
                  "bytes": len(wire), "sha256": build.digest(wire)}
        if build.read(framed)[0] != json.loads(raw):
            raise ValueError("Per-file pricing changed the decoded artifact")
        priced[alias] = {**action, "descriptor": framed}
    return priced


def best_subsets(actions):
    """Cross-check graph distance by enumerating the complete artifact sets."""
    goal = (1 << len(build.PARTS)) - 1
    ordered = sorted(actions)
    candidates = []
    for size in range(1, len(ordered) + 1):
        for selected in combinations(ordered, size):
            coverage, cost = 0, 0
            for alias in selected:
                coverage |= actions[alias]["mask"]
                cost += actions[alias]["descriptor"]["bytes"]
            if coverage == goal:
                candidates.append((cost, selected))
    return sorted(candidates)[:2]


def layout(index):
    name = f"read-overhead-layout-{index + 1}"
    base = bundles.layout(name, index + 30)
    fixture = base["fixture"]
    unframed = base["bands"]["original"]["actions"]
    conditions = {}
    for fee in PRICES:
        actions = with_read_overhead(name, unframed, int(fee))
        cost, route = bundles.shortest(actions)
        best, runner_up = best_subsets(actions)
        replay = bundles.verified_route(actions, route, fixture)
        if (best != (cost, tuple(sorted(route))) or runner_up[0] <= cost
                or replay["read_bytes"] != cost or replay["output_sha256"] != base["same_output_sha256"]):
            raise ValueError("Shortest-path, subset and physical replay evidence disagree")
        conditions[fee] = {
            "padding_per_read_bytes": int(fee), "actions": actions, "minimum": replay,
            "minimum_unique_artifact_set": True, "margin_to_runner_up_bytes": runner_up[0] - cost,
        }
    at_low, at_high = (conditions[fee]["minimum"]["path"] for fee in PRICES)
    if len(at_low) != 8 or len(at_high) != 4 or "bundle-wide" not in at_high:
        raise ValueError("The byte price should reverse the preferred route")
    return {"layout": name, "split": "evaluation", "same_output_sha256": base["same_output_sha256"],
            "fixture": fixture, "conditions": conditions}


def paired_switches(rows):
    """Preserve correctness and route changes for each matched price pair."""
    pairs = {}
    for row in rows:
        match = pairs.setdefault((row["model"], row["arm"], row["layout"]), {})
        if row["band"] in match:
            raise ValueError("A matched price cell contains more than one trial")
        match[row["band"]] = row
    output = {}
    for (model, arm, name), match in sorted(pairs.items()):
        if set(match) != set(PRICES):
            raise ValueError("The matched price pair is incomplete")
        low, high = (match[fee] for fee in PRICES)
        pair = {"layout": name}
        for label, row in (("low", low), ("high", high)):
            pair[f"{label}_exact"] = row["exact"]
            pair[f"{label}_optimal"] = row["excess_bytes"] == 0
            pair[f"{label}_excess_bytes"] = row["excess_bytes"]
            pair[f"{label}_read_actions"] = len(row["trace"])
            pair[f"{label}_full_compile"] = row["exact_full_compile"]
            pair[f"{label}_read_wide"] = any(step["alias"] == "bundle-wide" for step in row["trace"])
        joint = low["exact"] and high["exact"]
        pair["switched_at_graph_optimum"] = pair["low_optimal"] and pair["high_optimal"]
        pair["reused_same_artifacts"] = (
            {step["alias"] for step in low["trace"]} == {step["alias"] for step in high["trace"]}
            if joint else None
        )
        output.setdefault(model, {}).setdefault(arm, []).append(pair)
    return output


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    build.ROOT = parser.parse_args().output.resolve()
    build.ROOT.mkdir(parents=True, exist_ok=False)
    layouts = [layout(index) for index in range(4)]
    if len({case["same_output_sha256"] for case in layouts}) != len(layouts):
        raise ValueError("The four releases must be independent")
    proof = build.create(build.ROOT / "model-free-proof.json", {
        "verified_layouts": layouts, "condition_padding_bytes": list(map(int, PRICES)),
        "physical_model_calls": 0, "status": "verified_model_free",
    })
    print(json.dumps({"layouts": len(layouts), "proof_sha256": proof["sha256"], "model_calls": 0}))


if __name__ == "__main__":
    main()