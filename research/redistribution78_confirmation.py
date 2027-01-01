"""Exclude v78 development and every screened calibration price sheet from subsequent draws."""
import json
import re

from research.build_reuse import canonical, digest
from research.check_feasibility77 import check
from research.redistribution78_cohort import DOMAINS, PROTOCOLS, exclusions, sheet_bytes

FROZEN_SHA256 = "739e613d970ad0b1065911985df60b96425bca6a515b663e42917d27f49ca510"


def _merge(prior, body, row):
    check(len(prior) == row["prior"] and digest(canonical(sorted(prior))) == row["prior_sha256"],
          "earlier exclusions differ")
    keys = body.splitlines()
    check(keys == sorted(set(keys)) and len(keys) == row["reserved"], "invalid price index size or order")
    check(all(re.fullmatch("[a-f0-9]{64}", key) for key in keys), "invalid price signature")
    check(sheet_bytes(keys) == body.encode("ascii") and digest(sheet_bytes(keys)) == row["signatures_sha256"],
          "altered calibration index")
    check(prior.isdisjoint(keys), "overlap with earlier development")
    return prior.union(keys)


def formal_exclusions(domain):
    """Read the committed panel indices without accessing private assignments or model outputs."""
    check(domain in DOMAINS, "unknown domain")
    frozen = (PROTOCOLS / "redistribution-v78-frozen.json").read_text(encoding="ascii").encode("ascii")
    check(digest(frozen) == FROZEN_SHA256, "changed allocation record")
    row = json.loads(frozen)["domains"][domain]
    check(row["domain"] == domain and row["histories"] == 64, "wrong calibration panel")
    body = (PROTOCOLS / f"redistribution-v78-calibration-{domain}.sha256").read_text(encoding="ascii")
    return _merge(exclusions(domain), body, row)
