import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from research.build_reuse import canonical
from rigidity_benchmark.checklist37_check import fixtures
from rigidity_benchmark.checklist37_design import plan
from rigidity_benchmark.checklist37_trial import prepare
from rigidity_benchmark.checklist_portability import accounting, best_case, opportunity
from rigidity_benchmark.checklist_transfer import ReaderRequest, bind_reader, match, roster
from rigidity_benchmark.native_requests import TRANSFER_MODEL
from rigidity_benchmark.native_tools import SOURCE
from rigidity_benchmark.plan_scaffold import sign_tail
from rigidity_benchmark.split_tools import FINAL


def response(calls, **override):
    fields = dict(id="offline", model=TRANSFER_MODEL, status="completed", output=calls,
                  reasoning=dict(effort="high"), usage=dict(input_tokens=9, output_tokens=10))
    event = dict(type="response.completed", response=fields | override)
    return b"data: " + canonical(event) + b"\n\ndata: [DONE]\n\n"


def call(*commands, **override):
    args = canonical(dict(actions=list(commands))).decode("utf8")
    return dict(type="function_call", name="execute", status="completed", arguments=args) | override


class TestAssignment(TestCase):
    def test_bind_one_of_each_old_decision_to_the_new_reader(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            _, sources, _ = prepare(root/"pair", plan(), fixtures(root/"learning"))
        draws = dict(order_seed=91, f_bits=123, o_bits=456)
        scheduled, requests = bind_reader(plan(), sources, draws)
        self.assertEqual(set(requests), {f"formal-{i}" for i in range(5001, 5129)})
        self.assertEqual({r["source_slot"] for g in scheduled for r in g["sequence"]}, set(sources))
        self.assertTrue(set(requests).isdisjoint(sources))
        for g in scheduled:
            for r in g["sequence"]:
                old, new = sources[r["source_slot"]], requests[r["slot"]]
                self.assertEqual(old.content, new.content)
                self.assertIsNot(old.content, new.content)
                self.assertEqual(new.model, TRANSFER_MODEL)
                self.assertNotIn("max_output_tokens", json.loads(new.wire_bytes()))
        new.content["state"]["actions_left"] -= 1
        with self.assertRaises(ValueError):
            match(old, new)
        bad = {s: q for s, q in sources.items() if s != old.slot}
        with self.assertRaises(ValueError):
            bind_reader(plan(), bad, draws)

    def test_flip_one_bit_changes_exactly_one_treatment_pair(self):
        original = plan()

        def labels(f, o):
            groups = roster(original, 2026, f, o)
            return {(item["slot"], item["scene"]): item["arm"] for g in groups for item in g["sequence"]}

        base = labels(0, 0)
        for i in range(32):
            for f, o, arm in ((1 << i, 0, "F"), (0, 1 << i, "O")):
                alt = labels(f, o)
                diff = [k for k in base if base[k] != alt[k]]
                self.assertEqual([(k[1], base[k], alt[k]) for k in diff],
                                 [(i, arm+"0", arm+"1"), (i, arm+"1", arm+"0")])
        self.assertEqual(original, plan())
        for k in (-1, 2**32, False):
            with self.assertRaises(ValueError):
                roster(original, 12, k, 0)


class TestReader(TestCase):
    def setUp(self):
        self.content = dict(operation=FINAL, state=dict(actions_left=4))
        self.req = ReaderRequest("formal-5001", TRANSFER_MODEL, self.content)
        self.pipe = "lookup replay_then_select|select_then_replay"

    def decode(self, *items, **override):
        return self.req.decode_response("responses", response(list(items), **override))

    def test_equivalent_forms(self):
        plain = self.decode(call(self.pipe.replace("|", " "), "publish"))
        pipe = self.decode(call(self.pipe, "publish"))
        self.assertIsNotNone(plain["response"])
        self.assertFalse(plain["native_tool"]["would_fail_strict"])
        self.assertTrue(pipe["native_tool"]["would_fail_strict"])
        self.assertEqual(plain["response"], pipe["response"])

    def test_no_argument_repair_or_implicit_retries(self):
        valid = call(self.pipe)
        duplicate = '{"actions":[],"actions":' + json.dumps([self.pipe]) + '}'
        for rejected in ([], [valid, valid], [call(self.pipe, status="in_progress")],
                         [call(self.pipe, name="other")], [call(self.pipe.replace("|", "||"))],
                         [call(arguments=duplicate)], [call(arguments='{"actions":["publish"],"x":1}')],
                         [call("publish", self.pipe)], [call(self.pipe, *["publish"]*4)],
                         [dict(type="message", content=[dict(type="output_text", text="publish")])]):
            with self.subTest(n=len(rejected)):
                parsed = self.decode(*rejected)
                self.assertIsNone(parsed["response"])
                self.assertIs(parsed["native_tool"]["accepted"], False)

    def test_no_selection_between_ambiguous_completions(self):
        first = response([call(self.pipe)])
        with self.assertRaises(ValueError):
            self.req.decode_response("responses", first + response([call("publish")]))
        with self.assertRaises(ValueError):
            self.req.decode_response("responses", first + b'data: {"type":"response.failed"}\n')
        event = dict(type="response.incomplete", response=dict(
            id="offline", model=TRANSFER_MODEL, incomplete_details=dict(reason="max_output_tokens"),
            reasoning=dict(effort="high"), usage=dict(output_tokens=8192)))
        stopped = self.req.decode_response("responses", b"data: " + canonical(event))
        self.assertEqual(stopped["status"], "output_limit")
        self.assertIsNone(stopped["response"])

    def test_unknown_and_limit_are_separate(self):
        self.assertTrue(self.req.decode_response("responses", b"data: [DONE]\n")["error"])
        accepted = self.decode(call("publish"), usage=dict(output_tokens=8192))
        self.assertTrue(accepted["native_tool"]["accepted"])
        limit = self.decode(call("publish"), usage=dict(output_tokens=8193))
        self.assertEqual(limit["status"], "output_limit")
        self.assertNotIn("native_tool", limit)
        for kw in (dict(model=SOURCE), dict(reasoning={}), dict(reasoning=dict(effort="low")),
                   dict(usage={}), dict(usage=dict(output_tokens=-1))):
            with self.assertRaises(ValueError):
                self.decode(call("publish"), **kw)
        with self.assertRaises(ValueError):
            self.req.decode_response("google", b"{}")
        with self.assertRaises(ValueError):
            ReaderRequest("formal-5001", SOURCE, self.content).wire_bytes()


class TestBounds(TestCase):
    def test_attainment_with_all_possible_gain_and_loss_counts(self):
        for k in range(33):
            bound = best_case(k)
            p = [sign_tail(g, loss) for g in range(33-k) for loss in range(k+1) if g > loss]
            self.assertEqual(min(p, default=1.0), bound["best_two_sided_p"])
            self.assertEqual(bound["positive_result_possible"], k <= 26)
        self.assertEqual(best_case(27)["best_two_sided_p"], 0.0625)
        for k in (-1, 33, 3.5, True):
            with self.assertRaises(ValueError):
                best_case(k)

    def test_overlap_can_be_forced_and_eligibility_is_paired(self):
        rows = []
        for writer in range(16):
            for changed in (False, True):
                baseline = changed and writer < 9
                note = (not changed or writer > 1)
                rows.append(dict(writer=writer, changed=changed, arms=dict(
                    F0=dict(delivered=baseline), F1=dict(delivered=True),
                    O0=dict(delivered=note, product="delivered" if note else "old"))))
        limits = accounting(rows, "delivered")
        self.assertEqual(limits["min_overlap"], limits["max_overlap"])
        data = opportunity(rows, "0")
        self.assertEqual((data["eligible"], data["stable_help"], data["exact_old_loss"]), (9, 9, 2))
        with self.assertRaises(ValueError):
            opportunity(rows[:-1], "0")
