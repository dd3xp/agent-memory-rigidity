"""Post-registration diagnostic for v66. No notes, private rows, or provider calls."""

from .openness47_design import feasible
from .rollup_key_design import ARMS, order
from .rollup_key_score import CATEGORIES, COMPARISONS, aggregate, apply
from .rollup_output_keys import translate
from .rollup_cues import CELLS
from .schedule_offers import require


PRICES = ("original", "repriced")


def synthetic_choice(job, *, repair_only):
    """Use today's rows only. Check feasibility before committing a single vector."""
    legal = feasible(job)
    require(sorted(legal.values()) == [22, 34])
    by_name = min(legal, key=legal.get)
    mapped = translate(job, by_name, to_keys=True)
    if repair_only and translate(job, by_name, to_keys=False) in legal:
        return by_name
    return mapped


def counterexample(groups, seed):
    """Fix an illustrative behavior per arm, independent of any prior experience."""
    panels = {}
    for g in groups:
        arms = {arm: {} for arm in ARMS}
        for c in CELLS:
            job = order(g, seed, c)
            for arm in arms:
                vector = synthetic_choice(job, repair_only=arm == "procedure")
                arms[arm][c] = apply(job, vector, "submitted")
        panels[g["owner"]] = arms
    return aggregate(groups, seed, panels)


def _natural(x):
    require(type(x) is int and x >= 0)
    return x


def _directions(bills, prices):
    higher = lower = joint = possible_high = possible_low = 0
    require(set(bills) == set(CATEGORIES))
    for category, data in bills.items():
        require(set(data) == set(PRICES))
        for price in prices:
            row = data[price]
            h, l, n = (_natural(row[k]) for k in ("higher", "lower", "joint"))
            require(h+l+_natural(row["same"]) == n <= 32)
            require((row["net"] is None if not n else
                     type(row["net"]) is int and row["net"] == 12*(h-l)))
            joint += n
            higher += h
            lower += l
            # The unconverted cheapest vector can be costly here and only here.
            if category == "key_only":
                possible_high += h
                possible_low += l
    definite_high = higher-possible_high
    definite_low = lower-possible_low
    return dict(joint=joint, omitted_pairs=128*len(prices)-joint,
                higher=higher, lower=lower, net=12*(higher-lower) if joint else None,
                higher_compatible=possible_high, lower_compatible=possible_low,
                higher_incompatible=definite_high, lower_incompatible=definite_low,
                residual_range=[12*(definite_high-lower), 12*(higher-definite_low)] if joint else None)


def audit(summary):
    """Bound the ledger after optionally excluding each compatible costly choice.

    Descriptive accounting only. No probability, pooled effect or causal label.
    A tie is always kept at zero. Rejections and nonactions never become pairs.
    """
    require(summary["assigned"] == summary["observed"] == 768 and summary["histories"] == 32)
    expected = {a+"_vs_"+b for a, b in COMPARISONS}
    require(set(summary["comparisons"]) == expected and set(summary["conditions"]) == set(ARMS))
    output = {}
    for a, b in COMPARISONS:
        label = a+"_vs_"+b
        bills = summary["comparisons"][label]["bills"]
        item = {price: _directions(bills, (price,)) for price in PRICES}
        item["combined"] = _directions(bills, PRICES)
        for price in PRICES:
            r = item[price]
            undelivered = []
            ties = r["joint"]-r["higher"]-r["lower"]
            low_ties, high_ties = 0, ties
            for arm, side in ((a, "higher"), (b, "lower")):
                counts = summary["conditions"][arm][price]["all"]
                low, high, rejected, absent, matched = (_natural(counts[k]) for k in
                    ("cheap", "costly", "rejected", "not_submitted", "matches_untranslated_costly"))
                require(low+high+rejected+absent == 128 and matched <= min(high, 32))
                undelivered.append(rejected+absent)
                require(r[side+"_compatible"] <= matched and r[side+"_incompatible"] <= high-matched)
                # Each costly delivery outside this side's losses was either
                # tied or unmatched. Both arms must admit the same costly ties.
                unmatched = low+high-r["joint"]
                remaining = high-r[side]
                low_ties = max(low_ties, remaining-unmatched)
                high_ties = min(high_ties, remaining)
            require(max(undelivered) <= r["omitted_pairs"] <= sum(undelivered))
            require(low_ties <= high_ties)
        output[label] = item
    return output
