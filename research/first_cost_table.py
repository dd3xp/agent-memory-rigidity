"""Qualify a fixed-byte report that exposes the value of each first decision."""

from argparse import ArgumentParser
from fractions import Fraction
from pathlib import Path
import json

import evidence_selectivity as selectivity

env, build = selectivity.env, selectivity.build
REPORT_BYTES = 768
MODES = ("direct_costs", "computed_expected_costs")


def priced_reading(case, profile):
    condition = case["conditions"][profile]
    worlds = selectivity.conditioned_worlds(condition)
    expected = selectivity.candidate_costs(case["actions_by_encoding"], tuple(worlds))
    stored = {choice: Fraction(*cost) for choice, cost in condition["expected_bytes_by_first_action"].items()}
    if expected != stored:
        raise ValueError("The report must reproduce the weighted graph")
    graph_choice = condition["policy"]["inspect"]
    if graph_choice != min(expected, key=expected.get):
        raise ValueError("The table cannot introduce a new best decision")
    base = [{
        "action": name,
        "immediate_inspection_charge_bytes": condition["inspection_prices"].get(name, 0),
    } for name in (*env.SENSORS, "commit")]
    reported = [
        {**row, "expected_total_future_bytes_with_best_completion": float(expected[row["action"]])}
        for row in base
    ]
    reports = {}
    for name, rows in zip(MODES, (base, reported), strict=True):
        payload = {"first_actions": rows}
        path = build.ROOT / "cost_tables" / case["layout"] / profile / f"{name}.json"
        desc = env.write_packet(path, build.canonical(payload), REPORT_BYTES)
        decoded, charged = build.read(desc)
        if charged != REPORT_BYTES or decoded != payload:
            raise ValueError("A cost table differs from the read bytes")
        reports[name] = desc
    for row in reported:
        decimal = str(row["expected_total_future_bytes_with_best_completion"])
        if Fraction(decimal) != expected[row["action"]]:
            raise ValueError("The table altered a graph quote through rounding")
    with_costs = build.read(reports[MODES[1]])[0]["first_actions"]
    deduction = [{k: v for k, v in row.items() if k != "expected_total_future_bytes_with_best_completion"}
                 for row in with_costs]
    if deduction != build.read(reports[MODES[0]])[0]["first_actions"]:
        raise ValueError("Another source of context changed")
    return {"reports": reports, "inspection_reference": graph_choice,
            "available_in_every_actual_world": True, "fixed_predecision_read_bytes": REPORT_BYTES}


def qualify_case(index):
    case = selectivity.fresh_layout(index + 60)
    case["first_cost_table_by_profile"] = {name: priced_reading(case, name) for name in selectivity.PROFILES}
    return case


def read_table(case, profile, mode):
    """Return only the contents read from the verified fixed-price table."""
    table = case["first_cost_table_by_profile"][profile]
    descriptor = table["reports"][mode]
    contents, charged = build.read(descriptor)
    if charged != REPORT_BYTES or charged != table["fixed_predecision_read_bytes"]:
        raise ValueError("The actual price differs from the fixed acquisition charge")
    return {"contents": contents, "charged_read_bytes": charged, "file_sha256": descriptor["sha256"]}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    build.ROOT = parser.parse_args().output.resolve()
    build.ROOT.mkdir(parents=True, exist_ok=False)
    rows = [qualify_case(index) for index in range(4)]
    if len({row["same_output_sha256"] for row in rows}) != 4:
        raise ValueError("The four layouts must contain independent releases")
    proof = build.create(build.ROOT / "model-free-proof.json", {
        "physical_model_calls": 0, "verified_layouts": rows, "fixed_table_read_bytes": REPORT_BYTES,
    })
    print(json.dumps({"verified_layouts": len(rows), "equal_length_tables": len(rows) * 4,
                      "physical_model_calls": 0, "proof_sha256": proof["sha256"]}))


if __name__ == "__main__":
    main()
