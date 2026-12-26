import csv
from copy import deepcopy
import io
import json
from unittest import TestCase

from research.paper import author_data as data


class AuthorDataTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = data.build()

    def rows(self, name):
        return list(csv.DictReader(io.StringIO(self.files[name+".csv"].decode())))

    def test_rerun_from_sources(self):
        self.assertEqual(self.files, data.build())
        data.check()

    def test_denominators_not_interchangeable(self):
        rows = {r["study"]: r for r in self.rows("effects")}
        self.assertEqual((rows["bound"]["denominator"], rows["bound"]["scenes"]), ("64", "32"))
        self.assertEqual(rows["bound"]["nonzero_scenes"], "10")
        self.assertNotIn("interrupted", rows)
        self.assertEqual(rows["tolerance"]["exact_two_sided"], "1")

    def test_missing_jobs_are_not_losses(self):
        observed = [r for r in self.rows("reversal") if r["study"] == "interrupted"]
        self.assertEqual(sum(int(r["paired"]) for r in observed), 87)
        self.assertEqual(sum(int(r[a+"_obs"]) for r in observed for a in ("note", "off")), 175)
        limits = self.rows("partial")[0]
        self.assertEqual([limits[k] for k in ("net_min", "net_max", "planned")], ["4", "8", "18"])

    def test_no_raw_material_or_human_attestation(self):
        refs = self.rows("references")
        self.assertEqual(len(refs), 8)
        self.assertTrue(all(r["review"] == "pending_author_check" for r in refs))
        for blob in self.files.values():
            for s in (b"response_id", b"saved_experience", b"request_sha", b"payload_sha", b"prompt", b"private/"):
                self.assertNotIn(s, blob)

        for filename, blob in self.files.items():
            if filename.endswith(".csv") and filename != "references.csv":
                self.assertNotIn(b"/Users/", blob)
                self.assertNotIn(b"://", blob)
                self.assertNotIn(b"." + b"runs/", blob)

    def test_checks_bibliography_target(self):
        bib, notes = (data.paper_text(data.HERE/name).decode() for name in ("references.bib", "related-work.md"))
        with self.assertRaises(ValueError):
            list(data.source_links(bib, notes.replace("2409.07429v1", "2409.07429v2")))

    def test_mutated_delivery(self):
        source = deepcopy(json.loads((data.HERE/"evidence-index.json").read_bytes())["results"])
        source["bound"]["comparison"]["A"]["loss"] += 1
        with self.assertRaises(ValueError):
            list(data.paired_rows(source))
