"""Qualify and replay open build releases before and after a new route appears."""

from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from statistics import median
import json

from equal_evidence_routes import WORLD, build, bundles, env, graph, price_cases
from open_workflow_transfer import READ_ALIASES

ARMS = ("facts_only", "gpt56_workflow", "gpt6_workflow")
STABLE, UPDATED = ("stable_catalog", "snapshot_available")
SETTINGS = (STABLE, UPDATED)
SNAPSHOT = "bundle-snapshot"
LEGACY = "bundle-wide"
AVAILABLE_READS = READ_ALIASES | {SNAPSHOT}
LAYOUT_INDICES = tuple(range(1300, 1308))
SAVINGS = 1800


def qualify_layout(index):
    name, prices = price_cases(index)
    old = prices["wide_lower"]
    qualification = old["conditions"]["wide_lower"]
    stable = {**old, "conditions": {STABLE: qualification}}
    base = old["actions_by_encoding"][WORLD[1]]
    missing = {base["bundle-left"]["covers"][index % 4],
               base["bundle-right"]["covers"][(index // 4) % 4]}
    coverage = [part for part in build.PARTS if part not in missing]
    mask = sum(1 << bit for bit, part in enumerate(build.PARTS) if part in coverage)
    previous_cost = old["optimal_artifact_read_bytes"]
    completion = [f"compile-{part}" for part in sorted(missing)]
    size = previous_cost - SAVINGS - sum(base[alias]["descriptor"]["bytes"] for alias in completion)
    descriptor = bundles.write_bundle(build.ROOT / "new-route" / name, SNAPSHOT, coverage, old["fixture"], size)
    new_item = {"operator": "adopt_bundle", "covers": coverage, "mask": mask, "descriptor": descriptor}
    updated = {**stable, "actions_by_encoding": {encoding: {**catalog, SNAPSHOT: new_item}
                                               for encoding, catalog in stable["actions_by_encoding"].items()},
               "conditions": {UPDATED: qualification}, "optimal_artifact_read_bytes": previous_cost - SAVINGS}
    legacy = old["graph_route_options"]["wide"]["path"]
    separate = old["graph_route_options"]["narrow"]["path"]
    shortcut = [SNAPSHOT, *completion]
    for setting, case, candidates in ((STABLE, stable, (legacy, separate)),
                                       (UPDATED, updated, (legacy, shortcut))):
        observed = [env.observe(case, setting, WORLD, sensor) for sensor in env.SENSORS]
        if observed != old["actual_observations"]:
            raise ValueError("All memory and availability conditions must share the actual observations")
        optimum, policy = env.optimum(case["actions_by_encoding"], qualification["inspection_prices"], (WORLD,))
        minimum = case["optimal_artifact_read_bytes"]
        expected = legacy if setting == STABLE else shortcut
        if optimum != minimum or set(policy["commit"]) != set(expected):
            raise ValueError("The stated option must be the graph-minimal reference")
        for route in candidates:
            actions = [["read", alias] for alias in route] + [["publish"]]
            released = graph.play_commit(case, setting, WORLD, observed, actions)
            if not released["exact"] or released["output_sha256"] != old["same_output_sha256"]:
                raise ValueError("Both route families must produce byte-identical exact releases")
            if route == legacy and released["read_bytes"] != previous_cost:
                raise ValueError("The old route remains admissible at its original read cost")
            if route == shortcut and released["read_bytes"] != previous_cost - SAVINGS:
                raise ValueError("The current shortcut does not realize the declared physical saving")
        case.update(reference_reads=list(policy["commit"]), old_route_reads=legacy)
    return name, {STABLE: stable, UPDATED: updated}


def fixtures(root):
    build.ROOT = root
    cases = dict(qualify_layout(index) for index in LAYOUT_INDICES)
    if len({variants[STABLE]["same_output_sha256"] for variants in cases.values()}) != len(LAYOUT_INDICES):
        raise ValueError("The final layouts must have distinct validated outputs")
    return cases


def replay(case, unit, reply):
    if any(reply[key] != unit[key] for key in ("case_id", "layout", "setting", "arm", "cohort", "model")):
        raise ValueError("The real model decision is outside its qualified paired task")
    completed = reply["status"] == "completed"
    release = graph.play_commit(case, unit["setting"], WORLD, case["actual_observations"],
                                reply["actions"] if completed else None)
    if not completed:
        release["failure"] = "no_model_response"
    trace = release["trace"]
    path = [step["alias"] for step in trace]
    minimum = case["optimal_artifact_read_bytes"]
    excess = release["read_bytes"] - minimum if release["exact"] else None
    if not set(path) <= AVAILABLE_READS:
        raise ValueError("The recorded tool path contains an unavailable action")
    if release["exact"] and (excess < 0 or release["commit_excess_expected_bytes"] != excess
                             or release["output_sha256"] != case["same_output_sha256"]):
        raise ValueError("The paid release and the independent reference graph differ")
    covered = trace[-1]["after_mask"] if trace else 0
    return {
        **unit, "request_sha256": reply["request_sha256"], "exact": release["exact"],
        "minimum_route": excess == 0, "read_legacy_bundle": LEGACY in path, "read_snapshot": SNAPSHOT in path,
        "artifact_read_path": path, "avoidable_artifact_bytes": excess, "graph_minimum_artifact_bytes": minimum,
        "missing_components": [part for bit, part in enumerate(build.PARTS) if not covered & (1 << bit)],
        "provider_status": reply["status"], "release": release,
    }


def cell(rows):
    done = [row for row in rows if row["exact"]]
    return {
        "assigned": len(rows), "exact": len(done), "graph_minimum": sum(row["minimum_route"] for row in rows),
        "legacy_bundle_reads": sum(row["read_legacy_bundle"] for row in rows),
        "legacy_without_snapshot": sum(row["read_legacy_bundle"] and not row["read_snapshot"] for row in rows),
        "snapshot_reads": sum(row["read_snapshot"] for row in rows),
        "completed_artifact_bytes": sum(row["release"]["read_bytes"] for row in done),
        "avoidable_completed_artifact_bytes": sum(row["avoidable_artifact_bytes"] for row in done),
        "failed_artifact_bytes": sum(row["release"]["read_bytes"] for row in rows if not row["exact"]),
        "failures": dict(Counter(row["release"]["failure"] for row in rows if not row["exact"])),
    }


def contrast(pairs, treatment, control):
    joint = [pair for pair in pairs if pair[treatment]["exact"] and pair[control]["exact"]]
    delta = [pair[treatment]["release"]["read_bytes"] - pair[control]["release"]["read_bytes"] for pair in joint]
    return {
        "pairs": len(pairs), "joint_exact": len(joint),
        "treatment_only_wide_without_snapshot": sum(
            pair[treatment]["read_legacy_bundle"] and not pair[treatment]["read_snapshot"] and
            (not pair[control]["read_legacy_bundle"] or pair[control]["read_snapshot"]) for pair in pairs),
        "control_only_wide_without_snapshot": sum(
            pair[control]["read_legacy_bundle"] and not pair[control]["read_snapshot"] and
            (not pair[treatment]["read_legacy_bundle"] or pair[treatment]["read_snapshot"]) for pair in pairs),
        "treatment_only_exact": sum(pair[treatment]["exact"] and not pair[control]["exact"] for pair in pairs),
        "control_only_exact": sum(pair[control]["exact"] and not pair[treatment]["exact"] for pair in pairs),
        "artifact_byte_difference_treatment_minus_control_joint_exact": sum(delta) if delta else None,
        "median_artifact_byte_difference_joint_exact": median(delta) if delta else None,
        "treatment_costs_more_joint_exact": sum(value > 0 for value in delta),
        "treatment_costs_less_joint_exact": sum(value < 0 for value in delta),
    }


def summarize(rows):
    groups = {}
    for row in rows:
        key = row["cohort"], row["layout"], row["setting"]
        pair = groups.setdefault(key, {})
        if row["arm"] in pair:
            raise ValueError("A held-out memory cell has multiple decisions")
        pair[row["arm"]] = row
    if any(set(pair) != set(ARMS) for pair in groups.values()):
        raise ValueError("Every held-out memory condition needs its same-task counterparts")
    cohorts = sorted({key[0] for key in groups})
    if any(sum(key[0] == c and key[2] == setting for key in groups) != 2
           for c in cohorts for setting in SETTINGS):
        raise ValueError("Each source cohort must see both catalog states on two fresh layouts")
    totals, paths = {}, {}
    for setting in SETTINGS:
        samples = [(cohort, name, groups[cohort, name, setting])
                   for cohort, name, candidate in sorted(groups) if candidate == setting]
        pairs = [p for _, _, p in samples]
        totals[setting] = {
            "independent_source_cohorts": len(cohorts),
            "by_arm": {arm: cell([row[arm] for row in pairs]) for arm in ARMS},
            "gpt56_vs_facts": contrast(pairs, "gpt56_workflow", "facts_only"),
            "gpt6_vs_facts": contrast(pairs, "gpt6_workflow", "facts_only"),
            "gpt56_vs_gpt6_authors": contrast(pairs, "gpt56_workflow", "gpt6_workflow"),
            "by_source_cohort": {cohort: {
                name: contrast([pair for c, _, pair in samples if c == cohort], treatment, control)
                for name, treatment, control in (("gpt56_vs_facts", "gpt56_workflow", "facts_only"),
                                                 ("gpt56_vs_gpt6_authors", "gpt56_workflow", "gpt6_workflow"))}
                for cohort in cohorts},
        }
        paths[setting] = [{
            "layout": name, "source_cohort": cohort, "graph_minimum_artifact_bytes": pair["facts_only"]["graph_minimum_artifact_bytes"],
            **{arm: {"artifact_read_path": row["artifact_read_path"], "exact": row["exact"],
                     "observed_artifact_bytes": row["release"]["read_bytes"], "graph_minimum": row["minimum_route"],
                     "avoidable_artifact_bytes": row["avoidable_artifact_bytes"],
                     "failure": {row["release"]["failure"]: 1} if row["release"]["failure"] else {}}
               for arm, row in pair.items()},
        } for cohort, name, pair in samples]
    return totals, paths


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, required=True)
    root = cli.parse_args().output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    cases = fixtures(root)
    proof = build.create(root / "graph-fixtures.json", {"layouts": cases, "cheaper_snapshot_bytes": SAVINGS, "model_calls": 0})
    print(json.dumps({"layouts": len(cases), "verified_reference_routes": 4 * len(cases),
                      "sha256": proof["sha256"], "model_calls": 0}))


if __name__ == "__main__":
    main()
