from unittest import TestCase

from rigidity_benchmark.path_accounting import MATCHED_STATE, partition, summarize


def trial(arm, *, price=2944, repeats=1, exact=True, extra_turn=False):
    t = [{"status": "catalog_inspected"}]
    t.extend({"status": "read", "charged_bytes": price, "action": ["read", f"w2/{n}"]} for n in range(2))
    t.extend({"status": "materialized"} for _ in range(repeats))
    ready = dict.fromkeys(MATCHED_STATE)
    ready.update(minimum={"additional_work": 6144}, catalog_known=True, turn=2, trace_position=1)
    if extra_turn:
        ready["trace_position"] = 0
    result = {"trace": t, "catalog_bytes": 768, "artifact_bytes": 2*price, "operation_work": 256*repeats,
              "charged_work": 768+2*price+256*repeats, "exact": exact}
    return {"arm": arm, "first_slot": 1 if arm == "facts" else 4,
            "catalog_sha256": "x", "historical_facts_sha256": "y", "anchor": "w2",
            "reader_model": "test", "layout": "a", "world": "stable", "level": 1,
            "panel": "fixed", "cohort": 1, "probe": "natural", "states": [{},ready], "result": result}


class PathAccountingTest(TestCase):
    def test_first_cost_and_rework_counted_once(self):
        row = partition(trial("facts"), trial("procedure", price=4480, repeats=2))
        self.assertEqual((row["first"], row["later"], row["delta"]), (3072, 256, 3328))
        self.assertTrue(row["same_start"])
        row = partition(trial("facts", price=4480), trial("procedure", extra_turn=True))
        self.assertFalse(row["same_start"])
        self.assertEqual(row["delta"], -3072)

    def test_failed_work_is_retained_outside_the_completion_identity(self):
        rows = [partition(trial("facts", exact=f), trial("procedure", price=4480, exact=p))
                for f in (True, False) for p in (True, False)]
        out = summarize(rows)
        self.assertEqual(out["all_work_delta"], 4*3072)
        self.assertEqual(out["outcomes"]["both"]["components"]["first"], 3072)
        self.assertEqual(out["outcomes"]["neither"]["facts_work"], 6912)
        self.assertTrue(all("first" not in r for r in rows if r["outcome"] != "both"))

    def test_mismatched_conditions_and_bills_rejected(self):
        with self.assertRaisesRegex(ValueError, "conditions"):
            partition(trial("facts"), trial("procedure") | {"catalog_sha256": "different"})
        bad = trial("procedure")
        bad["result"]["charged_work"] += 1
        with self.assertRaisesRegex(ValueError, "bill"):
            partition(trial("facts"), bad)
