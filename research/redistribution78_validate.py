"""Validate a frozen v78 allocation before using the existing paired executor."""
from collections import Counter
import re

from research.build_reuse import canonical, digest
from research.check_feasibility77 import check
from research.check_redistribution78 import audit
from research.feasibility77_holdout import signatures
from research.feasibility77_order import verify
from research.feasibility77_replay import feasible
from research.feasibility77_run import layout
from research.redistribution78_cohort import DOMAINS, proof


def validate(batch, expected, *, prior=None):
    """Verify the frozen digest on workers. Check prior membership at allocation time."""
    domain = batch["domain"]
    check(domain in DOMAINS and len(batch["sample"]) == 64, "domain or quota")
    check(all(expected[k] == value for k, value in proof(batch).items()), "allocation fingerprint")
    keys = batch["new_signatures"]
    check(keys == sorted(set(keys)) and all(re.fullmatch("[0-9a-f]{64}", k) for k in keys),
          "invalid exclusion manifest")
    if prior is not None:
        check(len(prior) == batch["prior"] and digest(canonical(sorted(prior))) == batch["prior_sha256"]
              and prior.isdisjoint(keys), "prior overlap or changed index")
    rejected = batch["rejections"]
    check(all(row["reason"] in ("bounds", "overlap") for row in rejected), "unexpected rejection")
    indices = [h["candidate"] for h in batch["sample"]]
    skipped = [row["candidate"] for row in rejected]
    check(indices == sorted(indices) and skipped == sorted(skipped) and
          sorted(indices + skipped) == list(range(1, indices[-1]+1)), "screening order")
    counts, reserved, orders = Counter(), set(), []
    for h in batch["sample"]:
        family = h["family"]
        base, evidence = audit(domain, family)
        counts.update(evidence)
        tariffs = signatures(domain, family) | signatures(domain, base)
        check(len(tariffs) == 6 and reserved.isdisjoint(tariffs), "repeated tariff")
        reserved.update(tariffs)
        order = []
        for t, p, arm in h["sequence"]:
            check(type(t) is type(p) is int and t in (0, 1) and p in (0, 1), "test indices")
            price = min(feasible(domain, family["tests"][t][p]).values())
            order.append((t, "switch" if price == 88 else "keep", arm))
        orders.append(tuple(order))
    verify(tuple(orders))
    check(reserved.issubset(keys) and len(reserved) == 384, "missing panel signature")
    check(dict(counts) == batch["structure"], "enumeration mismatch")
    layout(batch)
