"""Prepare held-out cases and literal historical workflow conditions."""

from argparse import ArgumentParser
from pathlib import Path
import json

import first_cost_table as table

graph, build = table.selectivity, table.build
MAX_WORDS = 130


def author_task(verified_history):
    return {
        "task": {
            "objective": "Write one reusable workflow based on these exact successful earlier builds. "
                         "Capture what you would retain for future releases in that deployment.",
            "response_format": 'Return one JSON object with {"plan":[["save_workflow_memory","your note"]]}. '
                               f'Use up to {MAX_WORDS} words. Preserve any conditions that matter to the procedure.',
        },
        "verified_source_episodes": verified_history,
    }


def saved_workflow(actions):
    """Accept the one defined save action and preserve all text bytes."""
    if not isinstance(actions, list) or len(actions) != 1:
        return None
    action = actions[0]
    if not isinstance(action, list) or len(action) != 2 or action[0] != "save_workflow_memory":
        return None
    note = action[1]
    if not isinstance(note, str) or not 1 <= len(note.split()) <= MAX_WORDS:
        return None
    return note


def history_context(facts, note=None):
    historic = {"observed_history": facts}
    if note is not None:
        historic["model_authored_workflow_from_that_history"] = note
    return historic


def held_out_layout(index):
    case = graph.fresh_layout(index + 120)
    case["first_cost_table_by_profile"] = {
        profile: table.priced_reading(case, profile) for profile in graph.PROFILES
    }
    return case


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    build.ROOT = parser.parse_args().output.resolve()
    build.ROOT.mkdir(parents=True, exist_ok=False)
    targets = [held_out_layout(index) for index in range(4)]
    if len({case["same_output_sha256"] for case in targets}) != 4:
        raise ValueError("The target builds must be independent")
    receipt = build.create(build.ROOT / "model-free-proof.json", {
        "verified_layouts": targets, "physical_model_calls": 0,
        "author_initial_decisions": 1, "max_evaluation_decisions": 32,
    })
    print(json.dumps({"verified_layouts": len(targets), "model_calls": 0, "proof_sha256": receipt["sha256"]}))


if __name__ == "__main__":
    main()