"""Check for reused tasks after removing names, list order and price code spelling.

Uses task specifications only. Signatures are conservative: even nonidentical
tasks may collide. A repeated pattern with different prices is reported separately.
"""
from collections import Counter
from itertools import chain
import json
from pathlib import Path

from research.build_reuse import canonical, digest
from rigidity_benchmark import calibration74_design as pilot
from rigidity_benchmark import continuity76_design as last
from rigidity_benchmark import placement75_design as placement
from rigidity_benchmark import replanning73_design as previous
from rigidity_benchmark import structure72_design as base
from rigidity_benchmark.schedule_offers import require


def public_rollup_exclusions():
    """Additional seven-stream pilots beyond the v75 draw's original exclusion list."""
    from rigidity_benchmark import rollup43_design, price44_design, price45_design, price46_design

    blocked = set()
    for design in (rollup43_design, price44_design, price45_design, price46_design):
        for block in design.blocks():
            for job in [block.get("ledgers", block), *block["old"]]:
                blocked.add(placement.fingerprint(job["amounts"]))
    releases = Path(__file__).with_name("benchmark-results")
    for label in ("release-v48-crossed-notes", "release-v60-search-fee"):
        path = releases / label / "plan.json"
        blocked.update(placement.exclusions(json.loads(path.read_bytes())["schedule"]))
    return blocked


def rollup_exclusions(draw, allocation):
    """Private inputs stay with the owner. Use only aggregate pool counts for release."""
    path = Path(__file__).with_name("protocols") / "placement-v75.json"
    pin = json.loads(path.read_bytes())["allocation"]
    require(digest(canonical(draw)) == pin["draw_sha256"])
    require(digest(canonical(allocation)) == pin["allocation_sha256"])
    blocked = set(draw["excluded"])
    blocked.update(placement.exclusions(allocation["groups"]))
    require(len(placement.choices(blocked)) == pin["unused_test_vectors"])
    return blocked | public_rollup_exclusions()


def _route(job, price):
    levels = [["S"], *job["layers"], ["T"]]
    incoming, outgoing = {}, {}
    ranks = {}
    for i, layer in enumerate(levels):
        for name in layer:
            require(name not in ranks)
            incoming[name], outgoing[name], ranks[name] = [], [], i
    for u, v, bill in job["arcs"]:
        require(ranks[u]+1 == ranks[v])
        incoming[v].append(price(bill))
        outgoing[u].append(price(bill))
    role = {k: (i, sorted(incoming[k]), sorted(outgoing[k])) for k, i in ranks.items()}
    edges = [(role[u], price(bill), role[v]) for u, v, bill in job["arcs"]]
    return sorted(role.values()), sorted(edges)


def _schedule(job, price):
    names = set(job["jobs"])
    pred = {v: set() for v in names}
    for u, v in job["before"]:
        require(u in names)
        pred[v].add(u)
    for middle in sorted(names):
        for v in names:
            if middle in pred[v]:
                pred[v].update(pred[middle])
    require(all(v not in pred[v] for v in names))
    entries = {v: [] for v in names}
    for period, v, bill in job["offers"]:
        entries[v].append((period, price(bill)))
    role = {v: (sorted(entries[v]), len(pred[v]), sum(v in ps for ps in pred.values()))
            for v in names}
    return sorted(role.values()), sorted((role[u], role[v]) for v in names for u in pred[v])


def key(domain, job, *, priced=True):
    def price(bill):
        value = job["tariff"][bill] if "tariff" in job else bill
        require(type(value) is int and value > 0)
        return value if priced else 1

    encode = {"schedule": _schedule, "route": _route}[domain]
    return digest(canonical([domain, encode(job, price)]))


def tasks(family):
    return chain(family["practice"], *family["tests"].values())


def before_continuity(domain):
    """All practice and test versions of v72, v73 and v74, without response data."""
    original = (base.family(domain, i+1) for i in range(32))
    followup = (g["family"] for g in previous.sheets(domain)) if domain == "route" else ()
    calibration = (g["family"] for g in pilot.build("g35-"+domain)["groups"])
    return {key(domain, job) for group in chain(original, followup, calibration) for job in tasks(group)}


def exclusions(domain):
    """Reserve all ten priced jobs of every v76 development history."""
    blocked = before_continuity(domain)
    for group in last.build("g35-" + domain)["groups"]:
        require(accept(domain, group["family"], blocked))
    return blocked


def accept(domain, family, blocked):
    """Reject the whole family on any repeated priced job. Mutate only on success."""
    signatures = [key(domain, job) for job in tasks(family)]
    fresh = set(signatures)
    if len(fresh) != len(signatures) or not fresh.isdisjoint(blocked):
        return False
    blocked.update(fresh)
    return True


def capacity(domain, n=384, *, continuity=False):
    """Disposable public fixtures. Never use them as experimental allocations."""
    blocked = exclusions(domain)
    require(type(n) is int and n > 0)
    shape, overlaps = Counter(), 0
    before = len(blocked)
    for i in range(1, 2*n+1):
        if continuity:
            family = last.make_family(domain, "disposable-matrix-continuity-fixtures-v1", i)
        else:
            family = pilot.make_family(domain, "untested-matrix-capacity-fixtures-v1", i)
        if not accept(domain, family, blocked):
            overlaps += 1
            continue
        first = "early_fixed" if continuity else "early"
        shape[key(domain, family["tests"][first][0], priced=False)] += 1
        if sum(shape.values()) == n:
            break
    return dict(wanted=n, retained=sum(shape.values()), excluded=overlaps,
                prior_priced_signatures=before, fresh_priced_signatures=len(blocked)-before,
                unpriced_patterns=len(shape), maximum_pattern_count=max(shape.values(), default=0))


if __name__ == "__main__":
    for task in ("route", "schedule"):
        print(task, capacity(task), capacity(task, continuity=True))
