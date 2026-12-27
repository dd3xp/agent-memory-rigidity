"""Cross-check three distinct cohorts from public data. Never pool their outcomes."""

import json
from pathlib import Path
import runpy

ROOT = Path(__file__).resolve().parents[2]


def study(directory, verifier):
    folder = ROOT / directory
    data = json.loads((folder / "aggregates.json").read_bytes())
    runpy.run_path(str(folder / "check_tables.py"))[verifier](data)
    return data


def require(test):
    if not test:
        raise ValueError("Unreconciled booking comparison")


def both(rows, key):
    return [sum(r[a][key] for r in rows) for a in ("procedure", "facts")]


def recount():
    a = study("release-v54-better-choices", "check")
    b = study("release-v55-optional-schedules", "verify")
    c = study("release-v56-tariff-review", "verify")
    require([s["admissions"] for s in (a, b, c)] == [3, 3, 3])
    first = [r for r in a["cells"] if r["changed"] and r["width"] > 1]
    require(sum(r["n"] for r in first) == 24 and sum(r["joint"] for r in first) == 23)
    # A tied price alone would not establish the identity of a chosen schedule.
    require(both(first, "old") == [5, 5])
    require(both(first, "old_vs_cheaper") == [1, 1])
    require(both(first, "old_vs_dearer") == both(first, "old_vs_failure") == [0, 0])
    last = [r for r in first if r["width"] > 10]
    require([both([r for r in last if r["split"] == s], "old") for s in (False, True)]
            == [[2, 3], [0, 0]])

    second = [r for r in b["cells"] if r["changed"] and r["width"]]
    require(sum(r["joint"] for r in second) == 18)
    require(both(second, "lookup") == [18, 18] and both(second, "checked_standing") == [1, 0])
    require(both(second, "joint_work") == [292, 288])

    third = c["cells"]
    require(sum(r["joint"] for r in third) == 51 and both(third, "old") == [26, 26])
    assigned = [r for r in third if r["changed"] and r["start"] == "sale"]
    voluntary = [r for r in c["voluntary"] if r["changed"] and r["tickets"] == 3 and r["sale"]]
    require(both(assigned, "delivered") == both(assigned, "optimal") == [12, 12])
    require(both(assigned, "old") == [0, 0])
    require(both(voluntary, "delivered") == [10, 10] and both(voluntary, "returned") == [0, 1])
    require(both(voluntary, "booking_loss") == [0, 4])
    require(both(third, "joint_work") == [851, 856])
    require(b["retire"] and c["retire"])
    return {"separate_matched_pairs": [a["pairs"], b["pairs"], c["pairs"]], "pooled": False}


if __name__ == "__main__":
    print(json.dumps(recount()))
