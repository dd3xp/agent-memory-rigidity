"""Match the number of prefixes with a complete quotation, before timing and precedence."""
from collections import Counter
import json

from research.build_reuse import canonical, digest
from research.check_feasibility77 import check, lookup
from research.check_redistribution78 import _plans, audit
from research.feasibility77_holdout import signatures
from research.feasibility77_order import indices, template
from research.record79_confirmation import formal_exclusions as prior_exclusions
from research.redistribution78_cohort import DOMAINS, PROTOCOLS, sheet_bytes
from research.redistribution78_confirmation import _merge
from research.redistribution78_validate import validate as validate_base
from rigidity_benchmark.redistribution78_design import candidate

WIDTHS = (22, 23, 24, 25)
PER_WIDTH = 16
MAX_CANDIDATES = 8192


def breadth(domain, job):
    """Extend quoted offers without consulting fees, times or dependency constraints."""
    table = lookup(domain, job)
    frontier = {()}
    for position in range(1, 6):
        if domain == "route":
            frontier = {p + (b,) for p in frontier for a, b in table
                        if a == (p[-1] if p else "S")}
        else:
            check(domain == "schedule", "domain")
            frontier = {p + (b,) for p in frontier for a, b in table
                        if a == position and b not in p}
    return len({p[:k] for p in frontier for k in range(1, 5)})


def verify_breadth(domain, family, expected):
    """Independently enumerate all raw orders across all six tables."""
    check(type(expected) is int and expected in WIDTHS, "outside common support")
    for job in [*family["practice"], *family["tests"][0], *family["tests"][1]]:
        complete = [p for p, _ in _plans(domain, job, lookup(domain, job))]
        total = sum(len({p[:i] for p in complete}) for i in range(1, 5))
        check(total == expected, "inconsistent prefix count")


def select(domain, seed, prior, *, development=False):
    """Reserve every screened price. The live cohort stops at the first complete quota."""
    check(domain in DOMAINS and seed and type(development) is bool, "invalid inputs")
    blocked, sample, rejected = set(prior), [], []
    accepted, counts = Counter(), Counter()
    for index in range(1, (260 if development else MAX_CANDIDATES) + 1):
        base, panel = candidate(domain, seed, index)
        width = breadth(domain, base["practice"][0])
        keys = signatures(domain, base)
        if panel is not None:
            keys.update(signatures(domain, panel))
            check(len(keys) == 6, "price sheet collision")
        overlap = not keys.isdisjoint(blocked)
        blocked.update(keys)
        reason = None
        if overlap:
            reason = "overlap"
        elif panel is None:
            reason = "numeric"
        elif width not in WIDTHS:
            reason = "support"
        elif not development and accepted[width] >= PER_WIDTH:
            reason = "quota"
        if reason:
            rejected.append(dict(candidate=index, width=width, detail=reason,
                                 reason="overlap" if overlap else "bounds"))
            continue
        _, checks = audit(domain, panel, base)
        verify_breadth(domain, panel, width)
        accepted[width] += 1
        counts.update(checks)
        sample.append(dict(candidate=index, width=width, owner=len(sample) + 1, family=panel))
        if not development and len(sample) == 64:
            break
    check(set(accepted) == set(WIDTHS), "missing stratum")
    check(development or all(n == PER_WIDTH for n in accepted.values()), "incomplete quotas")
    return dict(domain=domain, prior=len(prior), prior_sha256=digest(canonical(sorted(prior))),
                new_signatures=sorted(blocked - prior), rejections=rejected,
                structure=dict(counts), sample=sample)


def validate(batch, expected, *, prior=None):
    """Verify the immutable allocation and recompute counts from submitted tables."""
    validate_base(batch, expected, prior=prior)
    tallies = Counter()
    events = sorted(batch["sample"] + batch["rejections"], key=lambda h: h["candidate"])
    check(len(events) <= MAX_CANDIDATES and "family" in events[-1], "screening boundary")
    for item in events:
        w = item["width"]
        if "family" in item:
            verify_breadth(batch["domain"], item["family"], w)
            tallies[w] += 1
        else:
            why = item["detail"]
            check(item["reason"] == ("overlap" if why == "overlap" else "bounds"), "exclusion")
            check(why in ("numeric", "overlap") or (why == "support" and w not in WIDTHS)
                  or (why == "quota" and w in WIDTHS and tallies[w] == PER_WIDTH), "skipped in quota")
    check(tallies == Counter({w: PER_WIDTH for w in WIDTHS}), "unbalanced strata")


def development():
    result = dict(study="breadth-v80", purpose="offline-only", model_calls=0, domains={})
    artifacts = {}
    for d in DOMAINS:
        batch = select(d, "breadth-v80-public-fixtures", prior_exclusions(d), development=True)
        keys = sheet_bytes(batch["new_signatures"])
        result["domains"][d] = dict(
            prior=batch["prior"], prior_sha256=batch["prior_sha256"], screened=260,
            histories=len(batch["sample"]), strata=Counter(h["width"] for h in batch["sample"]),
            reserved=len(batch["new_signatures"]), signatures_sha256=digest(keys),
            rejections=batch["rejections"], fixtures_sha256=digest(canonical(batch["sample"])),
            totals=batch["structure"])
        artifacts[f"breadth-v80-{d}.sha256"] = keys
    artifacts["breadth-v80-offline.json"] = (json.dumps(result, sort_keys=True, indent=2) + "\n").encode()
    return artifacts


def exclusions(domain):
    record = json.loads((PROTOCOLS / "breadth-v80-offline.json").read_bytes())
    check(record["study"] == "breadth-v80" and record["model_calls"] == 0, "development identity")
    body = (PROTOCOLS / f"breadth-v80-{domain}.sha256").read_text(encoding="ascii")
    return _merge(prior_exclusions(domain), body, record["domains"][domain])


def allocate(domain, sampling, order):
    check(sampling != order and sampling and order, "independent inputs")
    batch = select(domain, "breadth-v80/" + sampling, exclusions(domain))
    for h, plan in zip(batch["sample"], template(domain, "breadth-v80/" + order), strict=True):
        h["sequence"] = indices(domain, h["family"], plan)
    return batch


if __name__ == "__main__":
    for name, expected in development().items():
        check((PROTOCOLS / name).read_text("ascii").encode() == expected, "development mismatch")
        print(name, "verified")
