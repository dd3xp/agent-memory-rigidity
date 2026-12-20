from unittest import TestCase

from rigidity_benchmark.conflict30_mirrors import cells


def fixture():
    records = []
    for i in (1, 2):
        for arm, source in (("off", None), ("aligned", i), ("contrary", i ^ 3)):
            records.append(dict(panel=2, target=0, width=2, scene=10, arm=arm, writer=source,
                                incumbent=i, submitted=i, route="repeat", slot=len(records)))
    summary = dict(all=dict(n=2), receipts={k: dict(both_rebuilt=1)
                    for k in ("off", "source_east", "source_west")})
    return records, summary


class MirrorTest(TestCase):
    def test_fixed_authors(self):
        rows, summary = fixture()
        scene, = cells(rows, summary)
        self.assertEqual(scene["values"], ["E", "W"]*3)
        self.assertEqual(scene["slots"], [3, 0, 4, 2, 5, 1])
        rows[0]["route"] = "direct"
        with self.assertRaises(ValueError):
            cells(rows, summary)
        summary["receipts"]["off"]["both_rebuilt"] = 0
        scene, = cells(rows, summary)
        self.assertEqual(scene["values"][:2], ["E", "D"])

    def test_misassignment(self):
        rows, summary = fixture()
        with self.assertRaises(ValueError):
            cells(rows+rows[:1], summary)
        rows[1]["writer"] = 7
        with self.assertRaises(ValueError):
            cells(rows, summary)
