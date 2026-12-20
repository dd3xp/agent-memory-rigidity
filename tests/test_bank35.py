from collections import Counter
from unittest import TestCase

from research.build_reuse import canonical
from rigidity_benchmark.bank35_design import allowed_slots, bounded_sender, check_plan, plan, SOURCE
from rigidity_benchmark.bank35_trial import masks_for_triplet
from rigidity_benchmark.bank35_score import endpoints, summarize
from rigidity_benchmark.bank_exposure import MODES, scenario, expose
from rigidity_benchmark.common34_design import plan as parent_plan
from rigidity_benchmark.selective_graph import METHODS, ORDER


def request(item, records, note="a"):
    class Input:
        slot = item["slot"]

        def wire_bytes(self):
            data = dict(saved_experience=note, historical_facts=expose(records, item["mode"]))
            return canonical(dict(contents=[dict(parts=[dict(text=canonical(data).decode())])]))
    return Input()


class BankTest(TestCase):
    def test_existing_authors_fresh_files(self):
        old, new = parent_plan(), plan()
        self.assertTrue(set(g["heldout"] for g in new["schedule"]).isdisjoint(g["heldout"] for g in old["schedule"]))
        for x, y in zip(old["schedule"], new["schedule"], strict=True):
            for k in ("menu_seed", "contracts", "sources", "anchor_rank"):
                self.assertEqual(x[k], y[k])

    def test_exact_coverage_and_triples(self):
        a = plan()
        by_width = Counter()
        for g in a["schedule"]:
            self.assertEqual(len(g["sequence"]), 48)
            for i in range(0, 48, 3):
                trip = g["sequence"][i:i+3]
                self.assertEqual({x["mode"] for x in trip}, set(MODES))
                self.assertEqual(len({(x["triplet"], x["note_owner"], x["scene"]) for x in trip}), 1)
                self.assertEqual([x["position"] for x in trip], [0, 1, 2])
                for x in trip:
                    by_width[x["target"], x["width"], x["arm"], x["mode"]] += 1
        for original, fresh in zip(parent_plan()["schedule"], a["schedule"], strict=True):
            self.assertEqual(set(original["edge"]) & set(fresh["edge"]), set())
            self.assertIn(fresh["edge"][0] ^ fresh["edge"][1], (1, 2))
        self.assertEqual(len(by_width), 192)
        self.assertEqual(set(by_width.values()), {1})

    def test_stale_notes_balance(self):
        cells = [x for x in allowed_slots(plan()).values() if x["arm"] in ("east", "west")]
        self.assertEqual(Counter(x["note_owner"] for x in cells), Counter({n: 6 for n in range(1, 17)}))
        for x in cells:
            self.assertEqual(x["target"] ^ x["source_order"], 2 if x["arm"] == "east" else 1)

    def test_schedule_drift_fails(self):
        for field in ("target", "mode", "width", "reference", "arm", "note_owner"):
            a = plan()
            a["schedule"][1]["sequence"][3][field] = "other"
            with self.assertRaises(ValueError):
                check_plan(a)

    def test_no_acquisition_slots(self):
        slots = allowed_slots(plan())
        self.assertEqual(len(slots), 192)
        self.assertEqual({(s["phase"], s["model"]) for s in slots.values()}, {("evaluation", SOURCE)})
        self.assertNotIn("formal-0001", slots)

    def test_matched_inputs(self):
        bank = [dict(events=[dict(action=[METHODS[0], ORDER[0], ORDER[1]], status="materialized")]) for _ in range(8)]
        seen = {}
        a, b, c = plan()["schedule"][0]["sequence"][:3]
        masks_for_triplet(seen, a, request(a, bank), bank)
        with self.assertRaises(ValueError):
            masks_for_triplet(seen, b, request(b, bank, "changed"), bank)
        for x in (b, c):
            masks_for_triplet(seen, x, request(x, bank), bank)
        self.assertEqual(len(set(seen[a["triplet"]].values())), 1)
        with self.assertRaises(ValueError):
            masks_for_triplet(seen, c, request(c, bank), bank)

    def test_effects_and_gate(self):
        a = endpoints(scenario("only_full_helps"))
        self.assertTrue(a["joint_recovery"])
        self.assertEqual(a["primary"]["test"]["net"], 32)
        b = endpoints(scenario("any_bank_helps"))
        self.assertTrue(b["secondary_confirmatory"])
        self.assertFalse(b["joint_recovery"])
        self.assertEqual(b["secondary"]["test"]["net"], 0)

    def test_gate_includes_real_recovery(self):
        for name in ("symmetric_mistake", "blocked_with_bank", "induced_opposite", "opposite"):
            out = endpoints(scenario(name))
            self.assertFalse(out["secondary_confirmatory"])
            self.assertFalse(out["joint_recovery"])

    def test_incomplete_experiment_rejected(self):
        a = plan()
        with self.assertRaises(ValueError):
            summarize(a, dict(study=a["study"], rows=[]))

    def test_no_retry_overrun(self):
        calls = []
        send = bounded_sender(lambda *args: calls.append(1))
        body = canonical(dict(generationConfig=dict(maxOutputTokens=8192)))
        for _ in range(208):
            send("", body, "", "google")
        with self.assertRaises(RuntimeError):
            send("", body, "", "google")
        self.assertEqual(len(calls), 208)

    def test_wire_limits(self):
        send = bounded_sender(lambda *args: self.fail())
        for data, kind in [(b" "*32769, "google"), (b"{}", "other"),
                           (canonical(dict(generationConfig=dict(maxOutputTokens=9999))), "google")]:
            with self.assertRaises(ValueError):
                send("", data, "", kind)
