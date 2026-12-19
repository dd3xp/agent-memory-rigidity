import json
from unittest import TestCase

from research.build_reuse import canonical, digest
from rigidity_benchmark.note_literals import literals, summarize


class NoteLiteralsTest(TestCase):
    def test_counts_mentions_not_meanings(self):
        signs = literals("Avoid W1/0. w1/1, w12 or new_w3. LOOKUP. Replayed. inspect_catalog()", "w1")
        self.assertTrue(signs["anchor_as_sole_workspace"] and signs["lookup"] and signs["inspect_catalog"])
        self.assertFalse(signs["another_workspace"] or signs["replay_then_select"])
        self.assertFalse(literals("w1 w5", "w1")["anchor_as_sole_workspace"])
        self.assertFalse(any(literals(None, "w2").values()))

    def test_only_aggregate_counts_leave_the_reader(self):
        report = {"study": "release-v9-repetition"}
        rows, design = [], []
        for i in range(16):
            note = "secret_text W7 materialize w7" if i else None
            rows.append({"cohort": i+1, "memory": note, "facts_sha256": "h", "write": {"accepted": bool(i)},
                         "memory_sha256": digest(canonical(note))})
            design.append({"cohort": i+1, "sequence": "repeat" if i % 2 else "rotate", "anchor": "w7"})
        private = report | {"histories": rows}
        public = report | {"histories": [{k: v for k, v in r.items() if k != "memory"} for r in rows]}
        graphs = report | {"evaluation": design}
        out = summarize(private, public, graphs)
        self.assertEqual(out["repeat"]["materialize"], 8)
        self.assertEqual(out["rotate"]["anchor"], 7)
        self.assertEqual(out["rotate"]["histories"], 8)
        self.assertNotRegex(json.dumps(out), r"secret_text|w7|sha256|cohort")
        rows[1]["memory"] = "modified"
        with self.assertRaisesRegex(ValueError, "receipt"):
            summarize(private, public, graphs)
        rows.pop(1)
        with self.assertRaisesRegex(ValueError, "Missing"):
            summarize(private, public, graphs)
