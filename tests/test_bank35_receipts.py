"""The v35 archive must include one lock plus 192 decisions, with no new history files."""
from unittest import TestCase

from rigidity_benchmark.bank35_receipts import verify_checkpoints


class Inventory(TestCase):
    def setUp(self):
        self.rows = [dict(slot=f"formal-{n}") for n in range(3601, 3793)]
        self.lock = dict(inputs={row["slot"]: str(i) for i, row in enumerate(self.rows)})
        self.calls = [dict(slot=k, request_sha256=v) for k, v in self.lock["inputs"].items()]
        self.files = {r["slot"]+".json": r.copy() for r in self.rows}
        self.files["locked.json"] = self.lock

    def check(self):
        return verify_checkpoints(self.lock, self.rows, self.calls, self.files)

    def test_evaluation_only(self):
        self.assertEqual(self.check(), 192)

    def test_parent_histories_are_foreign(self):
        self.files.update({f"history-{i}.json": {} for i in range(16)})
        with self.assertRaises(ValueError):
            self.check()

    def test_wrong_row_with_right_count(self):
        self.files["formal-3611.json"] = self.rows[0]
        with self.assertRaises(ValueError):
            self.check()

    def test_uncounted_duplicate(self):
        self.calls[-1] = self.calls[0]
        with self.assertRaises(ValueError):
            self.check()

    def test_modified_input(self):
        self.calls[0]["request_sha256"] = "changed"
        with self.assertRaises(ValueError):
            self.check()
