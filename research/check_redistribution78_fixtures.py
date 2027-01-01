"""Rebuild the public diagnostic, new development panels and exclusion indexes."""
from collections import Counter
import json

from research.build_reuse import canonical, digest
from research.check_feasibility77 import check
from research.check_redistribution78 import unchanged_rows
from research.feasibility77_confirmation import formal_exclusions
from research.feasibility77_holdout import fixtures, signatures
from research.redistribution78_cohort import DOMAINS, PROTOCOLS, select, sheet_bytes
from rigidity_benchmark import feasibility77_design as baseline
from rigidity_benchmark.redistribution78_design import FIXTURE_SEED


def original_examples(domain):
    """Public deterministic fixtures only. No private calibration panel or responses."""
    counter, seen = Counter(), set()
    for index in range(1, 97):
        family = baseline.make_family(domain, baseline.FIXTURE_SEED, index)
        seen.update(signatures(domain, family))
        counter.update(unchanged_rows(domain, family["practice"]))
    check(seen == fixtures(domain), "public baseline examples")
    return dict(counter)


def build():
    report = dict(study="redistribution-v78", purpose="offline-only", model_calls=0, domains={})
    artifacts = {}
    for domain in DOMAINS:
        panel = select(domain, FIXTURE_SEED, 96, formal_exclusions(domain))
        rows = sheet_bytes(panel["new_signatures"])
        skipped = Counter(row["reason"] for row in panel["rejections"])
        report["domains"][domain] = dict(
            histories=len(panel["sample"]), prior=panel["prior"], reserved=len(panel["new_signatures"]),
            signatures_sha256=digest(rows), fixtures_sha256=digest(canonical(panel["sample"])),
            screened=panel["sample"][-1]["candidate"], rejected=dict(skipped),
            rejection_sha256=digest(canonical(panel["rejections"])),
            public_v77_unchanged_rows=original_examples(domain), totals=panel["structure"])
        artifacts[f"redistribution-v78-{domain}.sha256"] = rows
    artifacts["redistribution-v78-offline.json"] = (json.dumps(
        report, sort_keys=True, indent=2) + "\n").encode("ascii")
    return artifacts


if __name__ == "__main__":
    for name, expected in build().items():
        actual = (PROTOCOLS / name).read_text(encoding="ascii").encode("ascii")
        check(expected == actual, f"mismatch: {name}")
        print(name, digest(actual))
