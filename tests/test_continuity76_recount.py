"""No-model checks of the second count against the frozen development scorer."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from research.check_continuity76 import crosscheck
from rigidity_benchmark import continuity76_design as d
from rigidity_benchmark import continuity76_score as score
from rigidity_benchmark.structure72_request import execute


def simulate(cell):
    plan = d.build(cell)
    domain = d.CELLS[cell][1]
    histories, rows = [], []
    for g in plan["groups"]:
        f = g["family"]
        owner = g["owner"]
        action = {"order": list(f["a"])}
        old = [execute(domain, job, action, "completed") for job in f["practice"]]
        histories.append(dict(owner=owner, old=old, notes={"procedure": "Fixture"}))
        for spec in g["sequence"]:
            rev = spec["changed"]
            job = d.job(g, spec)
            answer = f["b" if rev else "a"]
            status = "completed"
            if rev and spec["width"] == "late":
                if (owner <= 5 and spec["arm"] == "procedure") or (owner == 6 and spec["arm"] == "facts"):
                    answer = f["a"]
                if owner == 7 and spec["arm"] == "procedure":
                    answer = answer[0] * len(answer)
                if owner == 8 and spec["arm"] == "facts":
                    status = "blocked"
            result = execute(domain, job, {"order": list(answer)}, status)
            rows.append(dict(owner=owner, slot=spec["slot"], result=result))
    usage = dict(input_tokens=None, output_tokens=None, reasoning_tokens=None)
    audit = [dict(slot=slot, model=plan["model"], physical_attempts=[dict(status="completed", usage=usage)])
             for slot in d.slots(plan)]
    return plan, dict(histories=histories, rows=rows, audit=audit)


class RecountTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.panels = {cell: simulate(cell) for cell in d.CELLS}
        summary = score.finalize({c: score.score(c, r) for c, (_, r) in cls.panels.items()})
        cls.summary = json.loads(json.dumps(summary))

    def test_preregistered_draw_and_prior_study_isolation(self):
        path = Path(__file__).resolve().parents[1] / "research/protocols/continuity-v76.json"
        registered = json.loads(path.read_bytes())
        self.assertEqual(registered["seed"], d.SEED)
        self.assertEqual(registered["cells"], {c: d.qualify(p) for c, (p, _) in self.panels.items()})
        self.assertEqual(registered["allocation"]["physical_cap_per_cell"], d.PHYSICAL)
        self.assertEqual(registered["allocation"]["logical_per_cell"], d.LOGICAL)
        summary = deepcopy(self.summary)
        summary["study"] = "calibration-v74"
        self.assertRaises(ValueError, crosscheck, self.panels, summary)

    def test_two_tasks_all_decisions_no_text(self):
        result = crosscheck(self.panels, self.summary)
        self.assertEqual(result["eligible_in_order"], ["late_shuffled", "late_fixed"])
        self.assertNotIn("Fixture", json.dumps(result))
        for matrix in result["matrices"].values():
            pairs = matrix["late_shuffled"]["changed"]
            self.assertEqual(pairs, {"B/A": 5, "A/B": 1, "B/rejected": 1, "absent/B": 1, "B/B": 24})
            self.assertIn("net_harm", matrix["early_shuffled"]["missed"])

    def test_partial_and_duplicate(self):
        with self.assertRaises(ValueError):
            crosscheck({"g35-route": self.panels["g35-route"]}, self.summary)
        panels = deepcopy(self.panels)
        rows = panels["g35-route"][1]["rows"]
        rows[-1] = rows[0]
        with self.assertRaises(ValueError):
            crosscheck(panels, self.summary)

    def test_charge_and_delivery_corruption(self):
        for field in ["cost", "delivered", "charges"]:
            panels = deepcopy(self.panels)
            row = panels["g35-schedule"][1]["rows"][0]["result"]
            row[field] = None
            with self.subTest(field=field), self.assertRaises(ValueError):
                crosscheck(panels, self.summary)

    def test_priority_and_effect_corruption(self):
        for key in ["priority", "fees", "delta"]:
            summary = deepcopy(self.summary)
            cell = summary["cells"]["g35-route"]
            if key == "priority":
                summary["shared_candidate"] = "late_fixed"
            elif key == "fees":
                cell["levels"]["late_shuffled"]["changed"]["pairs"]["net_cost"] = 60
            else:
                cell["paired_contrasts"]["joint"]["total"] += 1
            with self.subTest(key=key), self.assertRaises(ValueError):
                crosscheck(self.panels, summary)
