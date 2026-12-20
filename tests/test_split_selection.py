from copy import deepcopy
from dataclasses import replace
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.native_requests import TRANSFER_MODEL
from rigidity_benchmark.native_tools import SOURCE
from rigidity_benchmark.runner import Reply
from rigidity_benchmark.semantic_design import CATALOG_FEE
from rigidity_benchmark.split_audit import fake_adapter, fixtures, scripted
from rigidity_benchmark.split_forks import play
from rigidity_benchmark.split_selection import ALL, ARMS, LOCAL, contrast, cross, interval, schedule
from rigidity_benchmark.split_selection_control import audit, policy, projection_sizes
from rigidity_benchmark.split_tools import FINAL, LOOKUP
from tests.test_native_tools import fixture


class SelectionTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.tasks = fixtures(self.root / "test", 3, "distinct", 3, "warm")
        self.context = dict(prefix="test", facts=[dict(event=1)], note="fixture")

    def test_equal_lookup_rates_reverse_both_contrasts(self):
        result = audit(self.root / "control")
        self.assertEqual(result["model_calls"], 0)
        self.assertEqual(result["histories"], 6)
        self.assertEqual(len(result["menus"]), 7)
        self.assertEqual(result["fixture_decisions"],
                         dict(optional=420, optional_plus_local=504, optional_plus_either=504,
                              optional_plus_all=630, shared=126, fixed_only=336))
        for k, n, wins, successes in (("local", 6, 7, 11), ("changes", 9, 10, 17)):
            r = result["per_menu"][k]
            self.assertEqual(r["voluntary"], dict(facts=wins, note=wins-1))
            self.assertEqual(r["voluntary_inspectors"],
                             dict(delivered=dict(facts=n-1, note=n), denominator=dict.fromkeys(ARMS, n)))
            self.assertEqual(r["fixed"], dict.fromkeys(ARMS, successes))
            self.assertEqual([r["fixed_vs_voluntary"][a]["skip"]["gains"] for a in ARMS],
                             [successes-wins, successes-wins+1])
            self.assertEqual(r["fixed_bounds_from_voluntary"], interval(r["voluntary_inspectors"]["delivered"],
                                                                         dict.fromkeys(ARMS, n), 2*n))
        stable = result["per_menu"]["stable"]
        self.assertEqual(stable["voluntary_inspectors"]["denominator"], dict.fromkeys(ARMS, 0))
        self.assertEqual(stable["fixed_bounds_from_voluntary"]["lower"], -6)

    def test_lookup_decision_alone_depends_on_note_and_projection_matches_play(self):
        site = cross(self.tasks, policy(1), **self.context)
        for arm in ARMS:
            own = play(self.tasks, policy(1), **(self.context | {"note": None if arm == "facts" else "fixture"}))
            for r, row in zip(own["rows"], site["optional"][arm]["rows"], strict=True):
                self.assertEqual(r | {"slots": row["slots"]}, row)
        for k in LOCAL:
            facts, note = (site["fixed"][a][k] for a in ARMS)
            self.assertEqual(facts | {"slots": note["slots"]}, note)
            self.assertEqual(facts["trace"]["path"][0]["status"], "catalog_inspected")
            self.assertEqual(facts["catalog"], CATALOG_FEE)
            self.assertTrue(facts["delivered"])
        self.assertTrue(all(t.catalog is None and t.actions_used == 3 for t in self.tasks.values()))

    def test_all_lookup_patterns_and_optional_linking_cost(self):
        for choices in product(("unchanged", "selective", "always"), repeat=2):
            def adapter(req):
                return fake_adapter(choices[int("saved_experience" in req.content)])(req)
            q = sum(c != "unchanged" for c in choices)
            s = choices.count("always")
            both = cross(self.tasks, adapter, **self.context, order=schedule(ALL))
            costs = projection_sizes(both)
            self.assertEqual(costs["optional"], 8 + 2*q)
            self.assertEqual(costs["optional_plus_either"], 8 + 2*q + 3*(q == 1) + (s == 1))
            self.assertEqual(len(both["calls"]), 16-q-s)
            self.assertEqual(costs["shared"], 3*q+s)
            local = cross(self.tasks, adapter, **self.context)
            self.assertEqual(len(local["calls"]), 12)
            self.assertEqual(contrast([local]), contrast([both]))

    def test_both_wire_formats_and_reversed_order(self):
        tasks = fixtures(self.root / "cold", 4, "copies", 4, "cold")
        for model in (SOURCE, TRANSFER_MODEL):
            actual = []

            def respond(req):
                c = req.content
                actual.append(req.sha256)
                if len(actual) <= 4:
                    self.assertEqual(c["operation"], FINAL)
                    self.assertIsNotNone(c["current_catalog"])
                    self.assertEqual(c["actual_tool_receipts"][-1]["status"], "catalog_inspected")
                    self.assertEqual(c["state"]["actions_left"], 16)
                answer = req.decode_response(req.kind, fixture(req, [scripted(c, "selective")]))
                attempts = (dict(status="fixture", usage={"input_tokens": 10}),)
                return Reply(req.model, answer["status"], answer["response"], attempts, answer["id"])

            site = cross(tasks, respond, **self.context, model=model,
                         order=schedule()[::-1], optional_order=ARMS[::-1])
            self.assertEqual(len(actual), len(set(actual)))
            self.assertEqual(len(actual), 12)
            self.assertEqual(actual, [c["request_sha256"] for c in site["calls"]])
            self.assertEqual(site["usage"][model]["reported"]["input_tokens"], 120)
            self.assertEqual(contrast([site])["voluntary"], dict.fromkeys(ARMS, 2))

    def test_invalid_first_choice_and_failed_anchor_are_distinct_and_never_retried(self):
        offered = []

        def respond(req):
            offered.append(req.slot)
            standard = fake_adapter("selective")(req)
            if req.slot == "test-fixed-1":
                return replace(standard, status="blocked", text=None,
                               attempts=(dict(status="429", usage={}), *standard.attempts))
            if (req.content["operation"] == LOOKUP and "saved_experience" in req.content
                    and req.content["prepublication_check"] == "mismatch"):
                return replace(standard, status="invalid_tool", text=None)
            return standard

        site = cross(self.tasks, respond, **self.context)
        r = contrast([site])
        self.assertEqual(r["voluntary"], dict(facts=1, note=0))
        self.assertEqual(r["fixed"], dict(facts=1, note=2))
        self.assertEqual(r["fixed_vs_voluntary"]["note"]["invalid"], dict(total=2, gains=2, losses=0))
        self.assertEqual(site["fixed"]["facts"]["east"]["status"], "model_blocked")
        self.assertEqual(len(offered), 11)
        self.assertEqual(site["usage"][SOURCE]["physical_requests"], 12)
        self.assertEqual(site["usage"][SOURCE]["unknown"]["input_tokens"], 12)
        self.assertEqual(r["fixed_bounds_from_voluntary"], dict(lower=-1, upper=1, denominator_per_arm=2))

    def test_halt_on_unknown_attempt_and_bad_plan(self):
        def unknown(req):
            return replace(fake_adapter("selective")(req), status="unresolved")

        with self.assertRaisesRegex(ValueError, "Unknown response"):
            cross(self.tasks, unknown, **self.context)
        for kwargs in ({"note": None}, {"order": schedule()[:-1]}, {"order": schedule()*2},
                       {"optional_order": ("facts", "facts")}):
            with self.assertRaises(ValueError):
                cross(self.tasks, lambda req: self.fail(), **(self.context | kwargs))

    def test_incomplete_budget_and_receipt_tampering(self):
        site = cross(self.tasks, policy(1), **self.context)
        with self.assertRaises(ValueError):
            contrast([site, site])
        with self.assertRaises(ValueError):
            contrast([site], ("neither",))
        for field, value in (("without_note_sha256", "drift"), ("slot", "new"), ("worlds", 3)):
            case = deepcopy(site)
            case["calls"][1][field] = value
            with self.assertRaises(ValueError):
                contrast([case])
        broken = deepcopy(site)
        broken["fixed"]["note"]["west"]["delivered"] = False
        with self.assertRaises(ValueError):
            contrast([broken])

    def test_bounds_reach_both_endpoints_without_imputing_failures(self):
        for a, b, x, y in product(range(4), repeat=4):
            if a+x > 3 or b+y > 3:
                with self.assertRaises(ValueError):
                    interval(dict(facts=a, note=b), dict(facts=x, note=y), 3)
                continue
            possible = {b+v-a-u for u, v in product(range(x+1), range(y+1))}
            self.assertEqual(interval(dict(facts=a, note=b), dict(facts=x, note=y), 3),
                             dict(lower=min(possible), upper=max(possible), denominator_per_arm=3))
