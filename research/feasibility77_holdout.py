"""Keep disposable v77 examples out of every agent allocation.

The manifest stores only name/order-independent signatures of the visible
prices. Two clocks intentionally share a price sheet inside one history.
"""
from pathlib import Path
import json
import re

from research import matrix_holdout
from research.build_reuse import canonical, digest
from research.check_feasibility77 import price_keys
from rigidity_benchmark import feasibility77_design as design
from rigidity_benchmark.feasibility77_request import project

PROTOCOLS = Path(__file__).with_name("protocols")
PINS = {
    "route": "b340948f30dc3540d4e22130bbbb65d48a8007afaa4f5d38d5192ef9e74bcdeb",
    "schedule": "6330b241abb046afd6ebeb8523ba03676a2b0e8b45a392559644def555281df7",
}


def _require(ok):
    if not ok:
        raise ValueError("Invalid or repeated v77 price signature")


def signatures(domain, family):
    """A family can reserve its four sheets only if both timetables agree."""
    rows = family["tests"]
    _require(len(family["practice"]) == len(rows) == 2 and all(len(row) == 2 for row in rows))

    def prices(row):
        return [matrix_holdout.key(domain, project(domain, job)) for job in row]

    _require(prices(rows[0]) == prices(rows[1]))
    keys = price_keys(domain, family)
    _require(len(keys) == 4)
    return keys


def reserve(domain, family, blocked):
    keys = signatures(domain, family)
    if not keys.isdisjoint(blocked):
        return False
    blocked.update(keys)
    return True


def fixture_index(domain):
    """Reconstruct the published index without replaying the executor audit."""
    totals = json.loads((PROTOCOLS / "feasibility-v77-offline.json").read_bytes())["domains"][domain]
    blocked, prints = set(), []
    for i in range(1, 97):
        f = design.make_family(domain, design.FIXTURE_SEED, i)
        prints.append(digest(canonical(f)))
        _require(reserve(domain, f, blocked))
    _require(digest(canonical(prints)) == totals["fixtures_sha256"])
    _require(len(blocked) == totals["new_price_signatures"] == 384)
    return "".join(k + "\n" for k in sorted(blocked))


def fixtures(domain):
    path = PROTOCOLS / f"feasibility-v77-{domain}.sha256"
    body = path.read_text(encoding="ascii")
    keys = body.splitlines()
    _require(digest(body.encode("ascii")) == PINS[domain])
    _require(len(keys) == 384 and keys == sorted(set(keys)))
    _require(all(re.fullmatch("[0-9a-f]{64}", k) for k in keys))
    return set(keys)


def exclusions(domain):
    """Use a fresh mutable set per study. Add any later registered pilot before the main study."""
    prior = matrix_holdout.exclusions(domain)
    blocked = fixtures(domain)
    _require(blocked.isdisjoint(prior))
    return blocked | prior
