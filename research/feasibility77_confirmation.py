"""Permanent price-signature exclusions for confirmation after v77 calibration."""
from pathlib import Path
import json
import re

from research.build_reuse import digest
from research.check_feasibility77 import check
from research.feasibility77_holdout import exclusions

PROTOCOLS = Path(__file__).with_name("protocols")


def formal_exclusions(domain):
    check(domain in ("route", "schedule"), "unknown calibration domain")
    index = json.loads((PROTOCOLS / "feasibility-v77-frozen.json").read_bytes())["domains"][domain]
    body = (PROTOCOLS / f"feasibility-v77-calibration-{domain}.sha256").read_text(encoding="ascii")
    check(digest(body.encode("ascii")) == index["signatures_sha256"], "changed calibration index")
    keys = body.splitlines()
    check(len(keys) == 256 and sorted(set(keys)) == keys, "calibration quota")
    check(all(re.fullmatch("[0-9a-f]{64}", k) for k in keys), "invalid signature")
    prior = exclusions(domain)
    check(len(prior) == index["prior"] and prior.isdisjoint(keys), "overlap with earlier development")
    return prior | set(keys)
