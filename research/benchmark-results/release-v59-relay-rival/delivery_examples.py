"""Construct two complete synthetic v59 worlds with identical primary summaries."""

import json
from pathlib import Path
import runpy
import sys
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
if __name__ == "__main__":
    sys.path.insert(0, str(HERE.parents[2]))

from rigidity_benchmark import relay59_design as d
from rigidity_benchmark import relay59_score as s
from rigidity_benchmark.relay59_trial import execute, scripted


def hypothetical(plan, split, arm):
    """Introduce the same number of obsolete and other errors in each world."""
    with TemporaryDirectory() as path:
        report, _ = execute(Path(path)/"suite", plan, scripted, [0, 1]*18)
    for r in report["rows"]:
        if r["arm"] != arm or not r["changed"]:
            continue
        g = plan["schedule"][r["owner"]-1]
        role = g["role"]
        first, second = sorted(set(d.ROLES)-{role})
        if r["visible"] == role and r["goal"] == first:
            boxes = g["fixes"][role]
        elif r["visible"] != role and r["goal"] == (second if split else first):
            # Same two-box charge. An unchanged filler route, never either rival.
            boxes = next(f for k, move in r["routes"].items()
                         if k not in (r["selected"], r["rival"]) and len(f := d.repairs(r, move)) == 2)
        else:
            continue
        r["outcome"] = s.assigned_trace(r, dict(action="correct", boxes=boxes))
        if r["outcome"]["delivered"] or r["outcome"]["work"] != 4:
            raise ValueError("Expected a charged, unsuccessful correction")
    return report


def demonstrate(plan, arm):
    compare = runpy.run_path(str(HERE/"paired_outcomes.py"))
    audit = runpy.run_path(str(HERE/"check_tables.py"))["verify"]
    base, extra = [], []
    for split in (True, False):
        report = hypothetical(plan, split, arm)
        grouped = s.summarize(plan, report)
        audit(grouped)
        base.append(grouped)
        linked = compare["paired"](s.panels(plan, report)[1])
        compare["verify"](grouped, linked)
        extra.append(linked)
    if base[0] != base[1] or extra[0] == extra[1]:
        raise ValueError("Expected a collision in every registered aggregate")
    return dict(synthetic_only=True, model_calls=0, same_registered_summary=True, shared=base[0],
                errors_on_different_goals=extra[0], errors_on_same_goal=extra[1])


if __name__ == "__main__":
    study = json.loads((HERE/"plan.json").read_bytes())
    for name in d.ARMS:
        data = demonstrate(study, name)
        print(name, "identical registered summaries, both delivered under the alternate menu",
              *(data[k]["opposite_menu_on_old_loss"]["present"][name]["both"]
                for k in ("errors_on_different_goals", "errors_on_same_goal")))
