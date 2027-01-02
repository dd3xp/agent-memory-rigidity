"""Guard future assignments against every screened v80 practice or tariff."""
import json

from research.build_reuse import digest
from research.check_feasibility77 import check
from research.breadth80_cohort import exclusions
from research.redistribution78_cohort import DOMAINS, PROTOCOLS
from research.redistribution78_confirmation import _merge

FROZEN_SHA256 = "e230dfffbf600d33453328af84a0fbacc926bd7eea944ed74b706b335bba9782"


def formal_exclusions(domain):
    check(domain in DOMAINS, "unknown domain")
    raw = (PROTOCOLS / "breadth-v80-frozen.json").read_text("ascii").encode("ascii")
    check(digest(raw) == FROZEN_SHA256, "changed v80 allocation")
    record = json.loads(raw)
    row = record["domains"][domain]
    check(record["stage"] == "breadth-v80" and row["domain"] == domain and row["histories"] == 64,
          "wrong study or sample size")
    body = (PROTOCOLS / f"breadth-v80-calibration-{domain}.sha256").read_text("ascii")
    return _merge(exclusions(domain), body, row)
