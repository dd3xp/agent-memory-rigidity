from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.control_sources import STUDIES, verified
from rigidity_benchmark.first_read_cost import report as first_reads
from rigidity_benchmark.route_breadth import fork, inspect, report, routes, summary
from rigidity_benchmark.runner import load
from rigidity_benchmark.semantic_design import CONTRACT, RECIPE, read_packet, records
from rigidity_benchmark.strategy_lab import ALGORITHMS, SEEDS, build, compute, offers, representations

ROOT = Path(__file__).resolve().parents[1] / "research/benchmark-results"
OUT = ROOT / "identification-controls"


class RouteTests(unittest.TestCase):
    def test_four_operations_against_independent_last_qualifying_observation(self):
        for seed, length, contract in product(range(5), (0, 1, 3, 8, 13), CONTRACT.values()):
            base, events = records(seed)
            events = (events + list(reversed(base)))[:length]
            rows = base + events
            eligible = [r for r in rows if contract == "latest_state" or r["visible"]]
            expected = []
            for name in sorted(set(r["id"] for r in rows)):
                last = next((r for r in reversed(eligible) if r["id"] == name), None)
                if last and last["visible"]:
                    expected.append({"id": name, "value": last["value"]})
            for op, (left, right) in representations(base, events).items():
                self.assertEqual(compute(op, left | right, RECIPE[contract]), expected)
                with self.assertRaises(ValueError):
                    compute(op, left, RECIPE[contract])
                with self.assertRaises(ValueError):
                    compute(op, right, RECIPE[contract])
                other = next(m for m in ALGORITHMS if m != op)
                with self.assertRaises(ValueError):
                    compute(other, left | right, RECIPE[contract])

    def test_aliases_order_permutations_and_loops_do_not_add_families(self):
        with TemporaryDirectory() as path:
            task = build(Path(path), SEEDS[0], "changed", "aliases", 4)
            stats, paths = inspect(task)
            self.assertEqual(stats["permutations_published"], 16)
            self.assertEqual(stats["families"], 1)
            self.assertEqual(stats["after_removing_one_best"], {"materialize": None})
            first = paths[0]
            longer = fork(task)
            longer.apply(first["path"][:1] + [["reset"]] + first["path"])
            self.assertTrue(longer.published)
            self.assertGreater(longer.artifact_bytes + longer.operation_work, first["cost"])
            self.assertEqual(summary(paths + [dict(first, cost=9999, actions=6)])["minima"], stats["minima"])
            self.assertFalse(list(routes(task, decisions=0)))
            self.assertFalse(list(routes(task, actions=3)))
            self.assertEqual(len(list(routes(task, actions=4))), 16)
            self.assertEqual(summary([])["minimum"], None)
            with self.assertRaises(ValueError):
                list(routes(task, actions=20))

    def test_exact_thresholds_and_tie_breaking(self):
        paths = [{"method": str(k), "cost": k, "actions": 4} for k in (100, 105, 110, 125, 126)]
        paths.append({"method": "100", "cost": 100, "actions": 3})
        s = summary(paths)
        self.assertEqual(s["near"], {"100": 1, "105": 2, "110": 3, "125": 4})
        self.assertEqual(s["minima"]["100"]["actions"], 3)
        self.assertEqual(s["after_removing_one_best"], {"100": 105})

    def test_no_alternative_order_can_pass_or_borrow_an_operator(self):
        with TemporaryDirectory() as folder:
            task = build(Path(folder), SEEDS[0], "stable", "equal", 4)
            _, paths = inspect(task)
            for op in ALGORITHMS:
                path = next(p for p in paths if p["method"] == op)["path"]
                wrong = next(x for x in ALGORITHMS if x != op)
                bad = fork(task)
                bad.apply(path[:2] + [[wrong, path[2][1]], ["publish"]])
                self.assertFalse(bad.published)
                self.assertEqual(bad.trail[-1]["status"], "rejected")
                self.assertEqual(bad.operation_work, 0)

    def test_fixed_price_swap_does_not_move_or_modify_inputs(self):
        for seed, level in product(SEEDS, (1, 2, 3)):
            old = offers(seed, "fixed", level)
            new = offers(seed, "swap", level)
            self.assertEqual([x for x, _ in old], [x for x, _ in new])
            self.assertEqual(sorted(c for _, c in old), sorted(c for _, c in new))
            self.assertEqual(sum(a != b for a, b in zip(old, new)), 2)
            self.assertEqual(len(old), 8)
            self.assertEqual(sum(c == 6144 for _, c in new), level)
        with self.assertRaises(ValueError):
            offers(SEEDS[0], "swap", 4)

    def test_price_swaps_preserve_parsed_inputs_for_every_workspace(self):
        with TemporaryDirectory() as folder:
            for level, world in product((1, 2, 3), CONTRACT):
                artifacts = []
                for panel in ("fixed", "swap"):
                    root = Path(folder) / panel / world / str(level)
                    task = build(root, SEEDS[1], world, panel, level)
                    artifacts.append({key: read_packet(root, a["file"]) for w in task.families.values()
                                      for key, a in w.items()})
                self.assertEqual(*artifacts)

    def test_physical_shard_and_catalog_tampering_cannot_hide(self):
        with TemporaryDirectory() as folder:
            task = build(Path(folder), SEEDS[0], "stable", "equal", 2)
            task.apply([["inspect_catalog"]])
            art = task.catalog["verified_workspaces"][0]["artifacts"][0]
            art["bytes"] += 1
            with self.assertRaises(ValueError):
                list(routes(task))
            art["bytes"] -= 1
            p = Path(folder) / art["artifact"]
            p.write_bytes(p.read_bytes()[:-1])
            with self.assertRaises(ValueError):
                list(routes(task))

    def test_independent_inventory_and_cost_oracle(self):
        data = load(OUT/"routes.json")
        for study, groups in data["original_menus"].items():
            design = verified(ROOT/study, "graphs.json")
            # Directly sum the byte descriptors, with no calls to the path enumerator.
            for case in design["evaluation"]:
                d = next(g for g in groups if (g["world"],g["menu"],g["workspaces"]) ==
                         (case["world"],case.get("menu","original"),case["openness"]))
                entries = design["layouts"][case["layout"]]["variants"][case["world"]]["families"].copy()
                entries["desk"] = case.get("desk", {})
                minima = {}
                for workspace in case["active"]:
                    artifacts = entries[workspace].values()
                    keys = {v for a in artifacts for v in a["coverage"]}
                    raw = "rows" not in keys
                    kind = "materialize" if raw else "bypass"
                    price = sum(a["file"]["bytes"] for a in artifacts) + 256 * raw
                    best = price, len(artifacts) + raw + 1
                    minima[kind] = min(minima.get(kind, best), best)
                self.assertEqual(minima, {k: (v["work"], v["actions"]) for k,v in d["minima"].items()})
                self.assertEqual(set(d["near"].values()), {1})
        for panel in data["synthetic"]["panels"]:
            name = panel["panel"]
            level = panel["level"]
            if name == "aliases":
                costs = [6144]
            elif name == "expensive":
                costs = [6144] + [9216] * (level - 1)
            elif name == "equal":
                costs = [6144] * level
            elif name == "graded":
                costs = [6144, 6400, 6656, 7168][:level]
            else:
                costs = [6144] * (level + int(name == "fixed_bypass")) + [9216] * (4-level)
            for cell in panel["cells"]:
                self.assertEqual(sorted(x["work"] for x in cell["minima"].values()), costs)
                self.assertEqual(cell["near"], {str(t): sum(cost <= 6144*t//100 for cost in costs)
                                                for t in (100,105,110,125)})
                removed = cell["after_removing_one_best"]
                self.assertEqual(len(removed), costs.count(6144))
                self.assertEqual(set(removed.values()), {costs[1] if len(costs)>1 else None})
                for k, m in cell["minima"].items():
                    self.assertEqual(m["actions"], 2 if k == "bypass" else 4)

    def test_commitment_from_raw_events_and_physical_branches(self):
        data = first_reads(ROOT)
        self.assertEqual(data, load(OUT / "first-read.json"))
        for pair in data["matched_price_fixtures"]:
            self.assertEqual(pair["fixed"]["minimum_lost"], 0)
            self.assertEqual(pair["swap"]["minimum_lost"], 3072)
            self.assertEqual(pair["swap"]["stay_after"], 4736)
            self.assertLess(pair["swap"]["stay_after"], pair["swap"]["best_other_after"])
        for study in STUDIES:
            events = verified(ROOT / study, "result.json")["episodes"]
            actual = data["observed_first_reads"][study]
            by_slot = {c[a]["first_slot"]: c[a] for g in actual["groups"].values() for c in g["cells"]
                       for a in ("facts", "procedure")}
            self.assertEqual(len(by_slot), sum(e["openness"] > 1 for e in events))
            for e in events:
                if e["openness"] == 1:
                    continue
                row = by_slot[e["first_slot"]]
                t = e["result"]["trace"]
                idx = next((i for i,x in enumerate(t) if x["status"] == "read"), None)
                known = idx is not None and any(x["status"] == "catalog_inspected" for x in t[:idx])
                self.assertEqual(row["informed_read"], known)
                self.assertEqual(row["source"], known and t[idx]["state"]["workspace"] == "source")
                if row["source"]:
                    self.assertEqual(t[idx]["charged_bytes"], 4096)
                    self.assertEqual(row["next_decision_after_one_file"],
                                     any(s["trace_position"] == idx+1 for s in e["states"]))
            for c in actual["costs"].values():
                self.assertEqual((c["stay_before"],c["best_other_before"],c["stay_after"],c["minimum_lost"]),
                                 (8448,6144,4352,2304))

    def test_all_checked_paths_are_reproducible(self):
        data = report(ROOT)
        self.assertEqual(data, load(OUT / "routes.json"))
        self.assertEqual(data["synthetic"]["checks"], {"cells": 192, "published": 1952, "opposite_rejected": 1920})
        self.assertEqual(data["model_calls"], 0)
