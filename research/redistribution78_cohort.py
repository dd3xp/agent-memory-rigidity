"""Fixed ordering and price-sheet exclusions for v78. No API or live seed handling."""
from collections import Counter
import json
from pathlib import Path
import re

from research.build_reuse import canonical, digest
from research.check_feasibility77 import check
from research.check_redistribution78 import audit
from research.feasibility77_confirmation import formal_exclusions
from research.feasibility77_holdout import signatures
from research.feasibility77_order import indices, template
from rigidity_benchmark.redistribution78_design import candidate

PROTOCOLS = Path(__file__).with_name("protocols")
DOMAINS = ("route", "schedule")


def sheet_bytes(keys):
    return "".join(key + "\n" for key in sorted(keys)).encode("ascii")


def exclusions(domain):
    """Reserve all offline examples, including base panels rejected on numeric bounds."""
    earlier = formal_exclusions(domain)
    meta = json.loads((PROTOCOLS / "redistribution-v78-offline.json").read_bytes())["domains"][domain]
    body = (PROTOCOLS / f"redistribution-v78-{domain}.sha256").read_text(encoding="ascii")
    keys = body.splitlines()
    check(len(keys) == meta["reserved"] and keys == sorted(set(keys)), "fixture index size")
    check(all(re.fullmatch("[a-f0-9]{64}", k) for k in keys), "fixture index format")
    check(digest(body.encode("ascii")) == meta["signatures_sha256"], "fixture index hash")
    check(len(earlier) == meta["prior"] and earlier.isdisjoint(keys), "prior overlap")
    return earlier | set(keys)


def select(domain, seed, size, prior):
    """Take the first eligible panels. Keep the price keys of every screened base."""
    check(domain in DOMAINS and type(size) is int and 0 < size <= 96, "sample size")
    blocked = set(prior)
    sample, rejected, counts = [], [], Counter()
    for i in range(1, 20 * size + 1):
        base, panel = candidate(domain, seed, i)
        keys = signatures(domain, base)
        if panel is not None:
            keys.update(signatures(domain, panel))
            check(len(keys) == 6, "six distinct price sheets required")
        overlap = not keys.isdisjoint(blocked)
        blocked.update(keys)
        if panel is None or overlap:
            rejected.append(dict(candidate=i, reason="overlap" if overlap else "bounds"))
            continue
        _, checks = audit(domain, panel, base)
        counts.update(checks)
        sample.append(dict(candidate=i, owner=len(sample)+1, family=panel))
        if len(sample) == size:
            break
    check(len(sample) == size, "insufficient structural candidates")
    check(counts["tests"] == size*4 and counts["old_optimal"] == size*2, "unbalanced panels")
    return dict(domain=domain, prior=len(prior), prior_sha256=digest(canonical(sorted(prior))),
                new_signatures=sorted(blocked - prior), rejections=rejected,
                structure=dict(counts), sample=sample)


def assign(domain, sampling_seed, order_seed, prior):
    check(sampling_seed != order_seed, "use separate sampling and order seeds")
    batch = select(domain, sampling_seed, 64, prior)
    orders = template(domain, order_seed)
    for h, order in zip(batch["sample"], orders, strict=True):
        h["sequence"] = indices(domain, h["family"], order)
    return batch


def proof(batch):
    return dict(prior_sha256=batch["prior_sha256"], domain=batch["domain"],
                signatures_sha256=digest(sheet_bytes(batch["new_signatures"])),
                allocation_sha256=digest(canonical(batch)))
