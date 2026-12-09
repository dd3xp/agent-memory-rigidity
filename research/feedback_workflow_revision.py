"""Reproduce the held-out layouts and prepare a feedback-based memory revision."""

from argparse import ArgumentParser
from fractions import Fraction
from pathlib import Path
import json

import authored_prior_workflow as workflow
import evidence_selectivity as graph
import first_cost_table as tables

env, build, overhead, bundles = graph.env, graph.build, graph.overhead, graph.bundles
PROFILES = {"certificate_rare_positive": (1, 3), "encoding_rare_positive": (3, 1)}


def revision_task(original_note, observed_feedback):
    return {
        "task": {
            "objective": "Revise the saved procedure using the earlier successes and the new observed "
                         "first decisions. Keep applicable guidance and make explicit how to choose an "
                         "inspection order when the prior probabilities change.",
            "response_format": 'Return exactly {"plan":[["save_workflow_memory","the complete revised note"]]}. '
                               f'Use up to {workflow.MAX_WORDS} words.',
        },
        "literal_prior_workflow": original_note,
        "verified_historical_and_feedback_facts": observed_feedback,
    }


def initial_information(case, profile):
    worlds = graph.conditioned_worlds(case["conditions"][profile])
    certificate = 100 * Fraction(sum(w[0] for w in worlds), len(worlds))
    encoding = 100 * Fraction(sum(w[1] == "150" for w in worlds), len(worlds))
    if certificate.denominator != 1 or encoding.denominator != 1:
        raise ValueError("The prompt requires exact integer percentages for this cohort")
    return (f"Before any observation the wide bundle is current with probability {certificate}% "
            f"and stale otherwise. The 150 encoding has probability {encoding}% and the 100 "
            "encoding occurs otherwise. These two unknowns are independent. Apply those "
            "probabilities when minimizing expected bytes. An inspection settles only its own "
            "unknown. Later decisions must follow the actual delivered results.")


def distribution(case):
    current, high = case
    return {(valid, fee): (current if valid else 4 - current) * (high if fee == "150" else 4 - high)
            for valid, fee in env.WORLDS}


def held_out_layout(index):
    name = f"evidence-revision-layout-{index + 1}"
    data = bundles.layout(name, index + 210)
    original = data["bands"]["original"]["actions"]
    prices = {fee: overhead.with_read_overhead(name, original, int(fee)) for fee in overhead.PRICES}
    prices["150"] = graph.value.price_wide_bundle(name, "fixed_large_gain", prices["150"], 2400)
    case = {"layout": name, "fixture": data["fixture"], "same_output_sha256": data["same_output_sha256"],
            "actions_by_encoding": prices, "conditions": {}, "stale_wide_by_encoding": {
                fee: env.stale_counterpart(name, options, data["fixture"], fee) for fee, options in prices.items()
            }}
    for profile, odds in PROFILES.items():
        weights = distribution(odds)
        if weights[(True, "150")] != 3 or sum(weights.values()) != 16:
            raise ValueError("The two new profiles must preserve the same chance of both favorable outcomes")
        graph.witness(case, profile, weights)
    if tuple(case["conditions"][profile]["policy"]["inspect"] for profile in PROFILES) != env.SENSORS:
        raise ValueError("The held-out priors must admit an opposite optimal first decision")
    case["first_cost_table_by_profile"] = {profile: tables.priced_reading(case, profile) for profile in PROFILES}
    return case


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    build.ROOT = parser.parse_args().output.resolve()
    build.ROOT.mkdir(parents=True, exist_ok=False)
    layouts = [held_out_layout(index) for index in range(4)]
    if len({case["same_output_sha256"] for case in layouts}) != 4:
        raise ValueError("Target releases must be distinct")
    proof = build.create(build.ROOT / "model-free-proof.json", {
        "verified_layouts": layouts, "physical_model_calls": 0,
    })
    print(json.dumps({"verified_layouts": len(layouts), "model_calls": 0, "proof_sha256": proof["sha256"]}))


if __name__ == "__main__":
    main()
