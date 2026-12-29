"""Offline consistency checks for the settled v67 aggregate, never per-history answers."""

import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
from research.rollup_scope_overlap import check
from research.rollup_scope_public import decode
from research.rollup_scope_release import artifacts


def reproduce(tables_only):
    raw = (HERE / "summary.json").read_bytes()
    summary = decode(raw, synthetic=False)["data"]["summary"]
    repetitions = json.loads((HERE / "overlap.json").read_bytes())
    possibilities = check(repetitions, summary)
    if possibilities != [[20, 0, 5, 7], [19, 3, 2, 8]] or repetitions != {
            "expensive": [19, 3, 2, 8], "matched": [0, 0, 3, 29],
            "only_procedure": [19, 4, 1, 8]}:
        raise ValueError("Check the overlap report")
    for name, data in artifacts(raw, synthetic=False, tables_only=tables_only).items():
        if (HERE / name).read_bytes() != data:
            raise ValueError(f"Reproduction failed for {name}")
    prices = summary["by_price"]
    pairs = list(prices["changed"]["procedure_minus_rule"].values())
    if (sum(p["joint"] for p in pairs), sum(p["left_extra_cost"] for p in pairs)) != (94, 372):
        raise ValueError("Check the paired bills")
    for key, expected in (("stable", (287, 0, 26)), ("changed", (285, 33, 86))):
        cells = [c for arm in prices[key]["arms"].values() for c in arm["labels"].values()]
        delivered = sum(c["counts"]["old"] + c["counts"]["other"] for c in cells)
        expensive = sum(c["counts"]["old" if key == "changed" else "other"] for c in cells)
        if (delivered, expensive, sum(c["rejected_cost"] for c in cells)) != expected:
            raise ValueError("Check the marginal bills")
    print("Anonymous v67 counts, bills, overlap constraints and requested artifacts agree.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--tables-only", action="store_true")
    reproduce(cli.parse_args().tables_only)
