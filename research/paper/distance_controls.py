"""Offline edits to a draft and price controls on public seven-row tasks.

Keep the proposal rule separate from the evaluator. A synthetic price menu
never inherits a measured response. Indices in tariff permutations use the
generator's numerical order, before presentation shuffles.
"""
from collections import Counter
from fractions import Fraction
from functools import lru_cache
from itertools import combinations, permutations
import json
from math import comb

from research.paper.descent import descent
from research.paper.exchange_guard import enumerate_plans, exchanges
from research.paper.forced_accounts import accounts, require, sum_accounts
from research.paper.selective_memory import CHANGED_MULTI, F, P, old_counts
from research.paper.spare_quote import ORIGINAL, bill, swap
from rigidity_benchmark import awm64_design as design
from rigidity_benchmark import openness47_design as jobs


def disjoint(draft):
    """Replace every selected stream while preserving the number selected."""
    available = [i for i, x in enumerate(draft) if x == "0"]
    for choice in combinations(available, draft.count("1")):
        yield "".join("1" if i in choice else "0" for i in range(len(draft)))


def quote(rows, proposal, target, center, tolerance):
    picked = [r for r, x in zip(rows, proposal, strict=True) if x == "1"]
    if sum(r["amount"] for r in picked) != target:
        return None
    if abs(sum(r["volume"] for r in picked) - center) > tolerance:
        return None
    return sum(r["prices"][jobs.ORDERS[int(x)]] for r, x in zip(rows, proposal, strict=True))


def revise(job, draft):
    """Only an acceptable 34-unit draft opens the four-candidate check."""
    args = (job["target"], job["center"], job["tolerance"])
    rows = job["streams"]
    current = quote(rows, draft, *args)
    if current != 34:
        return draft, current, 0
    best, checked = draft, 0
    for alt in disjoint(draft):
        price = quote(rows, alt, *args)
        checked += 1
        if price is not None and price < current:
            best, current = alt, price
    return best, current, checked


def graphs():
    """Check the rule in display order against all legal plans."""
    for group in design.replica()["schedule"]:
        for width in jobs.WIDTHS:
            job = jobs.task(group, item={"width": width, "changed": True})
            reference = enumerate_plans(job)
            require(len(reference) == width)
            shown = [r["stream"] for r in job["streams"]]
            numerical = [sorted(shown).index(name) for name in group["names"]]
            display = [sorted(shown).index(name) for name in shown]
            fees = {}
            for route, fee in reference.items():
                code = "".join(route[i] for i in numerical)
                draft = "".join(route[i] for i in display)
                fees[code] = fee
                _, after, checked = revise(job, draft)
                require(code.count("1") == 3 and bill(ORIGINAL, code) == fee)
                require((code == jobs.A) == (fee == 34))
                require(checked == (4 if fee == 34 else 0))
                require(after == (min(reference.values()) if fee == 34 else fee))
            require(fees[jobs.A] == 34)
            if width != 1:
                require(min(fees.values()) == 22 and list(fees.values()).count(22) == 1)
                require(fees[jobs.B] == 22)
            yield width, tuple(sorted(fees))


def uniform_optimum_probability():
    # Four different replacement triples sampled from the other 34 triples.
    return 1 - Fraction(comb(33, 4), comb(34, 4))


def uniform_saving(prices):
    """E[34 - minimum valid bill] on a random sample of four other triples.

    All invalid triples have effective fee 34 because they cannot replace
    the draft. Of the 35 triples, exclude the current one before sampling.
    """
    require(prices.count(34) == 1 and all(0 < p <= 34 for p in prices))
    other = sorted(p for p in prices if p < 34)
    # The first sampled valid triple in price order can be paired with any
    # three later candidates, including rejected ones. Ties are arbitrary.
    return Fraction(sum((34-p) * comb(33-i, 3) for i, p in enumerate(other)),
                    comb(34, 4))


def random_bounds(panels, margins):
    lo = hi = Fraction(0)
    for w, n in zip((2, 8, 16), margins, strict=True):
        means = sorted(uniform_saving([bill(ORIGINAL, x) for x in g]) for g in panels[w])
        require(0 <= n <= len(means))
        lo += sum(means[:n])
        hi += sum(means[len(means)-n:])
    return [str(lo), str(hi)]


def accounting(panels):
    """Only original prices, and only recognized accepted old submissions."""
    counts = old_counts()
    out = {}
    for model, (cells, _) in accounts().items():
        results = {}
        for arm in (F, P):
            multi = sum_accounts(cells[k][arm] for k in CHANGED_MULTI)
            single = cells["1-changed"][arm]
            require(single.observed == 32)
            all_changed = sum_accounts([multi, single])
            margins = [counts[model][k][arm] for k in CHANGED_MULTI]
            old = sum(margins)
            require(multi.paid >= old * 34 and old <= multi.delivered)
            results[arm] = dict(
                observed=all_changed.observed, missing=128-all_changed.observed,
                delivered=all_changed.delivered, failed_fees=all_changed.failed_bill,
                forced_bills=single.delivered, avoidable_bills=old,
                extra_candidate_checks=4 * (single.delivered + old),
                paid=all_changed.paid, edited=all_changed.paid - 12*old,
                multi_paid=multi.paid, multi_delivered=multi.delivered,
                multi_edited=multi.paid - 12*old,
                expected_optima_uniform=str(old * uniform_optimum_probability()),
                expected_savings_uniform=random_bounds(panels, margins))
        out[model] = results
    return out


def opposite(menu):
    return tuple((b, a) for a, b in menu)


def outcome(legal, menu):
    fees = {x: bill(menu, x) for x in legal}
    winner = min(fees, key=fees.get)
    require(fees[winner] == 22 and list(fees.values()).count(22) == 1)
    near = min([fees[jobs.A]] + [p for x, p in fees.items() if exchanges(x, jobs.A) == 1])
    far = min([fees[jobs.A]] + [fees[x] for x in disjoint(jobs.A) if x in fees])
    reach = descent(fees, jobs.A)
    steps = reach["steps"] if reach["reachable"] == 22 else None
    return dict(distance=exchanges(winner, jobs.A), one_swap=near, disjoint=far,
                shortest_descent=steps, greedy_worst=reach["worst"])


@lru_cache(maxsize=1)
def candidates():
    # Reassign entire pairs of quotes. Preserve both charges on the old action.
    return frozenset(m for m in set(permutations(ORIGINAL)) if bill(m, jobs.A) == 34)


@lru_cache(maxsize=None)
def matches(legal):
    """Lock the full legal bill histogram separately at both prices."""
    def signature(m):
        return tuple(sorted(bill(m, x) for x in legal))

    ref = signature(ORIGINAL)
    reverse = signature(opposite(ORIGINAL))
    keep = frozenset(m for m in candidates() if signature(m) == ref)
    require(ORIGINAL in keep and all(bill(opposite(m), jobs.A) == 22 and
                                    signature(opposite(m)) == reverse for m in keep))
    return keep


def summaries(rows):
    def histogram(field):
        return dict(sorted(Counter("unreachable" if r[field] is None else str(r[field]) for r in rows).items()))

    return {k: histogram(k) for k in ("distance", "one_swap", "disjoint",
                                      "shortest_descent", "greedy_worst")}


def controls(graphs_by_width):
    """Count menus per graph and common menus. Never count price rows as samples."""
    common = set(candidates())
    moved, support, groups = [], Counter(), {}
    for width in (2, 8, 16):
        graphs_here = graphs_by_width[width]
        menus = [matches(g) for g in graphs_here]
        shared = frozenset.intersection(*menus)
        common.intersection_update(shared)
        original = []
        possible = 0
        for legal, tables in zip(graphs_here, menus, strict=True):
            start = outcome(legal, ORIGINAL)
            original.append(start)
            require(start["distance"] == 3)
            near = [(m, outcome(legal, m)) for m in tables]
            changes = [(m, end) for m, end in near if end["distance"] != start["distance"]]
            # At most one moving menu per task in these particular public tables.
            require(len(changes) <= 1)
            if changes:
                possible += 1
                menu, end = changes[0]
                support[menu] += 1
                moved.append((width, menu, start, end))
        groups[str(width)] = dict(jobs=len(graphs_here), common_menus=len(shared),
                                  job_menu_pairs=sum(map(len, menus)), movable=possible,
                                  original=summaries(original))
    require(len(common) == 1 and {w for w, _, _, _ in moved} == {8})
    best_n = max(support.values())
    winner, = [m for m, n in support.items() if n == best_n]
    positions = [i for i, (a, b) in enumerate(zip(ORIGINAL, winner, strict=True)) if a != b]
    require(len(positions) == 2 and swap(ORIGINAL, *positions) == winner)
    only_swap = [x for x in moved if x[1] == winner]

    def summarize(pairs):
        return dict(jobs=len(pairs), before=summaries([r[2] for r in pairs]),
                    after=summaries([r[3] for r in pairs]))

    return dict(distinct_menus=len(set(permutations(ORIGINAL))),
                old_charge_fixed=len(candidates()), common_to_all=len(common),
                widths=groups, table_support=sorted(support.values(), reverse=True),
                changed_distance=summarize(moved), best_single_swap=summarize(only_swap),
                swapped_rows_one_based=[i+1 for i in positions])


def calculate():
    panels = {w: [] for w in jobs.WIDTHS}
    for width, legal in graphs():
        panels[width].append(legal)
    require(all(len(rows) == 32 for rows in panels.values()))
    return dict(kind="v64_offline_draft_repair_and_synthetic_price_controls",
                ordinary_jobs=sum(map(len, panels.values())), ordinary_fees=accounting(panels),
                uniform_optimum_probability=str(uniform_optimum_probability()),
                synthetic=controls(panels))


if __name__ == "__main__":
    print(json.dumps(calculate(), indent=2, sort_keys=True))
