"""Post hoc conditional randomization reference for the prechosen v69 contrast.

Fixed slot outcomes under the sharp null. Condition on the position of
the third layout and on the control stratum. No individual data used.
"""
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import combinations_with_replacement, product
import json
from math import comb

from research.paper.delivery_tradeoff import RESULTS, require
from research.rollup_order_public import decode
from research.rollup_order_review import PLACES, STRATA, review
from rigidity_benchmark.rollup_order_design import CONTROLS, HISTORIES, POSITIONS

SOURCE = RESULTS / "release-v69-rollup-order"
HALF = 3  # Copies per permutation of the three layouts in each stratum.
SIZE = 2 * HALF


def layer_options(wins, losses):
    """All distinct slot margins, indexed by wins/losses sent early-first.

    In one six-history block let (a,b) be positive/negative observed
    changes among the three early-first assignments, (c,d) among the
    three near-first. Then a + d fixed slot contrasts are positive and
    b + c are negative, measured from earlier slot to later slot.
    """
    require(type(wins) is int and type(losses) is int)
    require(0 <= wins <= 18 and 0 <= losses <= 18 - wins)
    side = [(x, y) for x in range(HALF + 1) for y in range(HALF + 1 - x)]
    cells = [(a, b, c, d) for (a, b), (c, d) in product(side, repeat=2)
             if a + c <= wins and b + d <= losses]
    result = defaultdict(set)
    # No public counts distinguish blocks by the third layout's slot.
    # Their labels do not affect the tail, so enumerate up to permutation.
    for blocks in combinations_with_replacement(cells, len(PLACES)):
        if (sum(a + c for a, _, c, _ in blocks), sum(b + d for _, b, _, d in blocks)) != (wins, losses):
            continue
        first = (sum(t[0] for t in blocks), sum(t[1] for t in blocks))
        result[first].add(tuple(sorted((a + d, b + c) for a, b, c, d in blocks)))
    require(result)
    return result


@lru_cache(maxsize=None)
def kernel(plus, minus):
    """Reassign early-first to three of six sites. Integer multiplicities."""
    tied = SIZE - plus - minus
    require(type(plus) is int and type(minus) is int and min(plus, minus, tied) >= 0)
    result = Counter()
    for i, j in product(range(plus + 1), range(minus + 1)):
        k = HALF - i - j
        if 0 <= k <= tied:
            score = 2 * (i - j) - (plus - minus)
            result[score] += comb(plus, i) * comb(minus, j) * comb(tied, k)
    require(result.total() == comb(SIZE, HALF))
    return tuple(sorted(result.items()))


def distribution(blocks):
    masses = Counter({0: 1})
    for block in blocks:
        updated = Counter()
        for a, n in masses.items():
            for b, m in kernel(*block):
                updated[a + b] += n * m
        masses = updated
    require(masses.total() == comb(SIZE, HALF)**len(blocks))
    require(all(masses[x] == masses[-x] for x in masses))
    return masses


def tail_range(layers, threshold, first=None):
    """Extremize the tail over margins, never average compatible tables."""
    require(len(layers) == 2)
    candidates = set()
    for (x, left), (y, right) in product(layers[0].items(), layers[1].items()):
        if first is not None and tuple(i + j for i, j in zip(x, y, strict=True)) != first:
            continue
        for a, b in product(left, right):
            candidates.add(tuple(sorted(a + b)))
    require(candidates)
    counts = []
    for blocks in candidates:
        require(len(blocks) == len(PLACES) * len(STRATA))
        mass = distribution(blocks)
        require(mass[threshold] > 0)
        counts.append(sum(n for z, n in mass.items() if abs(z) >= abs(threshold)))
    total = comb(SIZE, HALF)**(len(PLACES) * len(STRATA))
    low, high = min(counts), max(counts)
    return dict(extreme=[low, high], total=total, two_sided=[low/total, high/total])


def one_loss_bound():
    """Independent upper check: only five discordances per stratum, net >= 8.

    Ignore observed orientations entirely. Count assignments with at most
    one loss among the ten discordances, then use sign symmetry.
    """
    def ways(n, k):
        return comb(n, k) if 0 <= k <= n else 0

    options = [(i, j) for i in range(6) for j in range(6 - i)]
    profiles = set()
    for blocks in combinations_with_replacement(options, 3):
        if sum(x + y for x, y in blocks) != 5:
            continue
        none, one = 1, 0
        for x, y in blocks:
            tied = 6 - x - y
            a = ways(tied, 3 - x)
            b = x * ways(tied, 4 - x) + y * ways(tied, 2 - x)
            none, one = none * a, none * b + one * a
        profiles.add((none, one))
    return max(2 * (a*c + a*d + b*c) for (a, b), (c, d) in product(profiles, repeat=2))


def calculate():
    raw = (SOURCE / "summary.json").read_bytes()
    science = review(decode(raw, synthetic=False)["data"])["science"]
    require(PLACES == POSITIONS == ("early", "near", "after"))
    require(STRATA == CONTROLS == ("facts", "awm_rule"))
    require(science["eligible"] == HISTORIES == 36 and science["withheld"] == 0)
    counts = []
    for label in STRATA:
        layer = science["by_control"][label]
        changes = layer["procedure"]["prices"]["changed"]["moves"]["early-near"]
        stats = [changes[key] for key in ("better", "worse", "same")]
        require(sum(stats) == layer["eligible"] == len(PLACES) * SIZE)
        counts.append(stats)
    primary = science["primary"]["test"]
    combined = list(map(sum, zip(*counts, strict=True)))
    require(combined == [primary[k] for k in ("positive", "negative", "zero")])
    net = combined[0] - combined[1]
    require(net == primary["net"] == 8)
    order = json.loads((SOURCE / "dispatch-order.json").read_bytes())
    early, near = order["early_sent_first"], order["near_sent_first"]
    require(sum(early) == sum(near) == 18)
    require(list(map(sum, zip(early, near, strict=True))) == combined)
    layers = [layer_options(w, l) for w, l, _ in counts]
    with_order = tail_range(layers, net, tuple(early[:2]))
    without_order = tail_range(layers, net)
    require(all(w + l == 5 for w, l, _ in counts))
    upper = one_loss_bound()
    require(with_order["extreme"][1] <= without_order["extreme"][1] <= upper)
    return dict(strata=dict(zip(STRATA, counts, strict=True)), dispatch=order,
                primary_sign_test=[primary["extreme"], primary["support"]],
                net=net, conditional_on_third_slot=dict(
                    including_order_margins=with_order, ignoring_order_margins=without_order,
                    upper_count_discordances_only=upper))


if __name__ == "__main__":
    print(json.dumps(calculate(), indent=2, sort_keys=True))
