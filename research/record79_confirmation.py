"""Guard future assignments against every screened v79 practice or tariff."""
import json

from research.build_reuse import digest
from research.check_feasibility77 import check
from research.record79_cohort import exclusions
from research.redistribution78_cohort import DOMAINS, PROTOCOLS
from research.redistribution78_confirmation import _merge

FROZEN_SHA256 = "bfad73dfe13d191e8411a19ecb8bce4cb6172f304ce4f3316cabf155f015937a"


def formal_exclusions(domain):
    check(domain in DOMAINS, "unknown domain")
    raw = (PROTOCOLS / "record-v79-frozen.json").read_text("ascii").encode("ascii")
    check(digest(raw) == FROZEN_SHA256, "changed v79 allocation")
    record = json.loads(raw)
    row = record["domains"][domain]
    check(record["stage"] == "record-v79" and row["domain"] == domain and row["histories"] == 64,
          "wrong study or sample size")
    body = (PROTOCOLS / f"record-v79-calibration-{domain}.sha256").read_text("ascii")
    return _merge(exclusions(domain), body, row)
