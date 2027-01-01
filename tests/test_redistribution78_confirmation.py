"""Only public exclusion records are needed to check the holdout boundary."""
import json
import unittest
from unittest.mock import patch

from research.build_reuse import digest
from research.redistribution78_cohort import exclusions, PROTOCOLS, sheet_bytes
from research.redistribution78_confirmation import formal_exclusions, _merge


class ReservationTests(unittest.TestCase):
    def test_all_screened_prices_are_reserved(self):
        for domain, accepted, rejected in (("route", 64, 72), ("schedule", 64, 41)):
            with self.subTest(domain=domain):
                prior = exclusions(domain)
                keys = formal_exclusions(domain)
                # Two shifted practices, two base practices and two tests per accepted history.
                # Both base practices and both tests also count for each out-of-bounds panel.
                self.assertTrue(prior < keys)
                self.assertEqual(len(keys - prior), accepted * 6 + rejected * 4)
                body = (PROTOCOLS / f"redistribution-v78-calibration-{domain}.sha256").read_text("ascii")
                self.assertEqual(keys - prior, set(body.splitlines()))

    def test_changed_manifest_and_unknown_domain(self):
        with self.assertRaisesRegex(ValueError, "unknown domain"):
            formal_exclusions("other")
        with patch("pathlib.Path.read_text", return_value="{}"):
            with self.assertRaisesRegex(ValueError, "changed allocation record"):
                formal_exclusions("route")

    def test_truncation_overlap_and_changed_prices(self):
        prior = exclusions("route")
        info = json.loads((PROTOCOLS / "redistribution-v78-frozen.json").read_bytes())["domains"]["route"]
        body = (PROTOCOLS / "redistribution-v78-calibration-route.sha256").read_text("ascii")
        with self.assertRaisesRegex(ValueError, "earlier exclusions"):
            _merge(set(), body, info)
        with self.assertRaisesRegex(ValueError, "index size"):
            _merge(prior, body.split("\n", 1)[1], info)
        with self.assertRaisesRegex(ValueError, "altered calibration index"):
            _merge(prior, body.rstrip(), info)
        forged = sheet_bytes([*body.splitlines()[1:], min(prior)])
        with self.assertRaisesRegex(ValueError, "overlap"):
            _merge(prior, forged.decode(), dict(info, signatures_sha256=digest(forged)))
