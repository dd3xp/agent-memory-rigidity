"""Identification from pooled failed charges. No submitted vectors are read."""
from itertools import combinations_with_replacement, product
import json
from typing import NamedTuple

from rigidity_benchmark import awm64_design, openness47_design as jobs
from research.paper.forced_accounts import accounts, require


class Profile(NamedTuple):
    charge: int
    amount_ok: int
    chosen_b: int
    also_valid_at_8_and_16: int
    edits_from_a: int
    edits_from_b: int


def distance(left, right):
    return sum(a != b for a, b in zip(left, right, strict=True))


def candidates(group, changed):
    tasks = {w: jobs.task(group, item=dict(width=w, changed=changed)) for w in (1, 2, 8, 16)}
    feasible = {w: jobs.feasible(t) for w, t in tasks.items()}
    a, b = (jobs.display(x, group["names"]) for x in (jobs.A, jobs.B))
    require(set(feasible[1]) == {a} and set(feasible[2]) == {a, b})
    rows = sorted(tasks[1]["streams"], key=lambda r: r["stream"])
    for w in (2, 8, 16):
        other = sorted(tasks[w]["streams"], key=lambda r: r["stream"])
        require(tasks[w]["target"] == tasks[1]["target"] and len(feasible[w]) == w)
        require(all(x[k] == y[k] for x, y in zip(rows, other, strict=True)
                    for k in ("stream", "amount", "prices")))
        require(b in feasible[w] and feasible[w][b] == (22 if changed else 34))
    out, amount_at_b_price = set(), set()
    for bits in product((0, 1), repeat=7):
        proposal = "".join(map(str, bits))
        fee = sum(r["prices"][jobs.ORDERS[z]] for r, z in zip(rows, bits, strict=True))
        amount = sum(r["amount"] * z for r, z in zip(rows, bits, strict=True))
        ok = amount == tasks[1]["target"]
        if ok and fee == (22 if changed else 34):
            amount_at_b_price.add(proposal)
        if proposal != a:
            also = all(proposal in feasible[w] for w in (8, 16))
            out.add(Profile(fee, int(ok), int(proposal == b), int(also),
                            distance(proposal, a), distance(proposal, b)))
    require(amount_at_b_price == {b})
    return out


def pools(options, count, charge):
    """Repeated profiles refer to different anonymous tasks, not repeated submissions."""
    return {
        Profile(*map(sum, zip(*combo, strict=True)))
        for combo in combinations_with_replacement(options, count)
        if sum(x.charge for x in combo) == charge
    }


def bounds(profiles):
    require(bool(profiles))
    out = {}
    for key in Profile._fields[1:]:
        values = [getattr(p, key) for p in profiles]
        out[key] = [min(values), max(values)]
    return out


def check_three(common, union):
    # Construct aggregate witnesses valid for ANY three distinct task identities.
    require(any(p.edits_from_a == 3 and p.amount_ok == 0 for p in common))
    require(any(p.also_valid_at_8_and_16 == 3 and p.chosen_b == 0 for p in common))
    require(any(p.chosen_b == 1 and p.amount_ok == 2 for p in common))
    require(all(p.chosen_b == 0 or p.amount_ok < 3 for p in union))
    low, high = bounds(common), bounds(union)
    require(low == high)
    return low


def calculate():
    raw = accounts()
    groups = awm64_design.replica()["schedule"]
    require(len(groups) == 32)
    changed = [candidates(g, True) for g in groups]
    common, union = set.intersection(*changed), set.union(*changed)
    solo = raw["3.1"][0]["1-changed"]
    f = solo["facts"]
    require((f.observed, f.missed) == (32, 3))
    require(all(solo[a].delivered == 32 for a in solo if a != "facts"))
    inner, outer = (pools(options, f.missed, f.failed_bill) for options in (common, union))
    ranges = check_three(inner, outer)
    # A witness for the strongest alternative must work on each anonymous job.
    require(any(p.charge == 30 and p.also_valid_at_8_and_16 for p in common))
    require(all(any(p.charge == fee and p.edits_from_a == 1 for p in common)
                for fee in (28, 34)))
    require(28 + 28 + 34 == 3 * 30 == f.failed_bill)
    stable = [candidates(g, False) for g in groups]
    cells, comparisons = raw["3.5"]
    checks = {}
    for key, options in (("1-stable", stable), ("1-changed", changed)):
        f35 = cells[key]["facts"]
        require(f35.observed == 32 and f35.missed == 1)
        # Each job must permit the same bounds for the known aggregate price.
        possible = [bounds({p for p in rows if p.charge == f35.failed_bill})
                    for rows in options]
        fields = ("amount_ok", "chosen_b", "edits_from_a", "edits_from_b")
        projection = {k: possible[0][k] for k in fields}
        require(all(all(x[k] == projection[k] for k in fields) for x in possible))
        checks[key] = dict(rejected=f35.missed, charge=f35.failed_bill,
                           ranges=projection, gains=comparisons[key]["procedure"]["gained"],
                           losses=comparisons[key]["procedure"]["lost"])
    return dict(source="v64", kind="public_bounds_not_action_estimates",
                condition="facts", sheets_per_price=len(groups),
                changed_31=dict(rejected=f.missed, charge=f.failed_bill, ranges=ranges,
                                common_and_union_extrema_equal=True),
                checks_35=checks)


if __name__ == "__main__":
    print(json.dumps(calculate(), sort_keys=True, indent=2))
