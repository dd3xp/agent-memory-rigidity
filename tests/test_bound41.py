"""Public, model-free controls for the single-call intervention."""
from collections import Counter
from itertools import permutations, product
import json
import unittest

from research.build_reuse import canonical
from rigidity_benchmark.bound41_design import ARMS, SOURCE, allowed_slots, assignment, plan
from rigidity_benchmark.bound41_request import ReleaseRequest, fingerprint
from rigidity_benchmark.bound_release import score
from rigidity_benchmark.competing_score import randomization
from rigidity_benchmark.diversity_state import sites
from rigidity_benchmark.split_release import PAIRS
from rigidity_benchmark.split_tools import FINAL


def fixture():
    entries = [dict(workspace=k, kind=v[0]) for k, v in sites(123456, 3, 2).items()]
    req = ReleaseRequest("formal-5001", SOURCE, dict(operation=FINAL, state=dict(actions_left=19),
                         current_catalog=dict(current_view_contract=dict(east="one", west="two")),
                         available_workspaces=entries))
    args = dict(workspace=entries[1]["workspace"], first=0, east=PAIRS[1][0], west=PAIRS[1][1])
    return req, dict(functionCall=dict(name="release", args=args))


def raw(*parts, finish="STOP"):
    return canonical(dict(candidates=[dict(finishReason=finish, content=dict(parts=parts))]))


class ReleaseTests(unittest.TestCase):
    def test_all_orders_with_fair_swap(self):
        assignments = {tuple(assignment(p, b)) for p in permutations(range(4), 2) for b in (0, 1)}
        self.assertEqual(assignments, set(permutations(ARMS)))

    def test_complete_cross_same_author(self):
        roster = plan()
        self.assertEqual(len(allowed_slots(roster)), 128)
        for group in roster["schedule"]:
            exposures = Counter()
            for cell in group["sequence"]:
                writer, arm = cell["writer"], cell["arm"]
                self.assertEqual(writer is None, arm == "off")
                if writer is not None:
                    self.assertEqual(group["sources"].index(writer) ^ cell["target"],
                                     {"A": 1, "B": 2, "matched": 0}[arm])
                    exposures[writer, arm, cell["width"]] += 1
            self.assertEqual(exposures, Counter(product(group["sources"], ARMS[1:], range(1, 5))))
        roster["schedule"][1]["sequence"][0]["target"] ^= 1
        with self.assertRaises(ValueError):
            allowed_slots(roster)

    def test_compiled_call_and_native_contract(self):
        req, part = fixture()
        body = json.loads(req.wire_bytes())
        self.assertEqual(body["generationConfig"]["thinkingConfig"]["thinkingLevel"], "HIGH")
        decl, = body["tools"][0]["functionDeclarations"]
        self.assertEqual(decl["name"], "release")
        self.assertEqual(set(decl["parameters"]["required"]), {"workspace", "first", "east", "west"})
        decoded = req.decode_response("google", raw(dict(text="private", thought=True), part))
        self.assertTrue(decoded["native_tool"]["accepted"])
        site = req.content["available_workspaces"][1]
        self.assertEqual(json.loads(decoded["response"])["actions"],
                         [["read", site["workspace"]+"/0"], ["read", site["workspace"]+"/1"],
                          [site["kind"], *PAIRS[1]], ["publish"]])

    def test_ambiguous_or_unfinished_call_is_not_a_submission(self):
        req, part = fixture()
        dup = raw(part).replace(b'"first":0', b'"first":1,"first":0')
        self.assertNotEqual(dup, raw(part))
        for b in (dup, raw(part, part), raw(part, dict(text="override")), raw(part, finish="MAX_TOKENS"),
                  raw(dict(functionCall=dict(name="execute", args=dict(actions=["publish"]))))):
            self.assertFalse((req.decode_response("google", b).get("native_tool") or {}).get("accepted"))

    def test_no_default_or_fabricated_site(self):
        for field in ("workspace", "east", "west", "first"):
            req, part = fixture()
            del part["functionCall"]["args"][field]
            self.assertIsNone(req.decode_response("google", raw(part))["response"])
        for patch in ({"workspace": "w8"}, {"first": False}, {"first": "0"}, {"x": 1}):
            req, part = fixture()
            part["functionCall"]["args"].update(patch)
            self.assertIsNone(req.decode_response("google", raw(part))["response"])

    def test_mask_only_designated_observables(self):
        req, _ = fixture()
        data = req.content
        contract = data["current_catalog"]["current_view_contract"]
        base = fingerprint(req, None, contract)
        data["saved_experience"] = "toy"
        self.assertEqual(base, fingerprint(req, "toy", contract))
        contract["east"] = "two"
        another = fingerprint(req, "toy", contract)
        self.assertNotEqual(base[0], another[0])
        self.assertEqual(base[1], another[1])
        data["source_order"] = 0
        self.assertNotEqual(base[1], fingerprint(req, "toy", contract)[1])

    def test_contrast_sign_and_exact_tail(self):
        for t, ref, a, b in product(range(4), *([(*range(4), None)]*3)):
            self.assertEqual(score(t, ref, a, b), -score(t, ref, b, a))
            if ref != t or a == b:
                self.assertEqual(score(t, ref, a, b), 0)
        for v in ([2, -1, 0, 1], [0]*5, [-2]*6):
            n = sum(abs(sum(x*s for x, s in zip(v, signs))) >= abs(sum(v))
                    for signs in product((-1, 1), repeat=len(v)))
            self.assertEqual(randomization(v)["extreme"], n)
        self.assertEqual(randomization([2]*5 + [0]*27)["two_sided_p"], 1/16)
