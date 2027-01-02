"""Separate v79 development and calibration prices, including all screened candidates."""
from collections import Counter
import json

from research.build_reuse import canonical, digest
from research.check_feasibility77 import check
from research.redistribution78_cohort import DOMAINS, PROTOCOLS, assign, select, sheet_bytes
from research.redistribution78_confirmation import formal_exclusions as prior_exclusions


def development():
    """Exhaustively check a deterministic sample without touching calibration assignments."""
    summary = dict(study="record-v79", purpose="offline-only", model_calls=0, domains={})
    artifacts = {}
    for domain in DOMAINS:
        prior = prior_exclusions(domain)
        panel = select(domain, "record-v79-public-fixtures", 32, prior)
        keys = sheet_bytes(panel["new_signatures"])
        summary["domains"][domain] = dict(
            prior=len(prior), prior_sha256=panel["prior_sha256"], histories=len(panel["sample"]),
            screened=panel["sample"][-1]["candidate"], reserved=len(panel["new_signatures"]),
            rejections=panel["rejections"], signatures_sha256=digest(keys),
            fixtures_sha256=digest(canonical(panel["sample"])), totals=panel["structure"])
        artifacts[f"record-v79-{domain}.sha256"] = keys
    artifacts["record-v79-offline.json"] = (json.dumps(summary, sort_keys=True, indent=2) + "\n").encode()
    return artifacts


def exclusions(domain):
    from research.redistribution78_confirmation import _merge
    prior = prior_exclusions(domain)
    record = json.loads((PROTOCOLS / "record-v79-offline.json").read_bytes())
    check(record["study"] == "record-v79" and record["model_calls"] == 0, "wrong development study")
    body = (PROTOCOLS / f"record-v79-{domain}.sha256").read_text(encoding="ascii")
    return _merge(prior, body, record["domains"][domain])


def allocate(domain, sampling, order):
    """Use the unchanged v78 selector, with disjoint seed namespaces and cumulative reservations."""
    check(sampling != order and sampling and order, "independent inputs")
    return assign(domain, "record-v79/" + sampling, "record-v79/" + order, exclusions(domain))


if __name__ == "__main__":
    for name, expected in development().items():
        check((PROTOCOLS / name).read_text("ascii").encode() == expected, "development mismatch")
        print(name, "verified")
