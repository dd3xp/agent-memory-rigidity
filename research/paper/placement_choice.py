"""Which fixed input works at both tariffs? Post hoc, settled aggregates only."""

from collections import Counter
import json

from research import rollup_context_public as context
from research import rollup_order_public as order
from research.paper.delivery_tradeoff import Loss, RESULTS, require
from research.rollup_context_review import ARMS, STARTS
from research.rollup_order_review import MASKS, PLACES, PRICES, STRATA, review

OLD = RESULTS / "release-v68-rollup-context" / "summary.json"
NEW = RESULTS / "release-v69-rollup-order" / "summary.json"


def low_pair(frequency, n):
    """One count per history. Each bit requires low delivery at both prices."""
    require(all(len(k) == 2 and all(bit in (0, 1) for bit in k)
                and type(v) is int and v >= 0 for k, v in frequency.items()))
    require(sum(frequency.values()) == n)
    keep = frequency.get((1, 1), 0)
    gain = frequency.get((0, 1), 0)
    loss = frequency.get((1, 0), 0)
    return dict(left=keep+loss, right=keep+gain, improved=gain, worsened=loss,
                both_layouts=keep, either_layout=keep+loss+gain)


def v68_overlap(stable, changed, grid, n):
    """Project a layout pair without inventing a match between tariffs.

    In these v68 pairs all stable deliveries cost 22. At most one
    history has an incomplete stable pair. The published cross-price
    direction for that exception must determine its changed low bits.
    """
    def nonzero(matrix):
        return [(left, right, v) for left, row in matrix.items()
                for right, v in row.items() if v]

    base = nonzero(stable)
    require(sum(v for _, _, v in base) == n)
    require(all(k in ("old", "rejected") for a, b, _ in base for k in (a, b)))
    missing = [(a, b, count) for a, b, count in base if "rejected" in (a, b)]
    require(sum(v for _, _, v in missing) <= 1)
    require(sum(grid["None"].values()) == len(missing))
    bins = Counter()
    directions = {}
    for left, right, count in nonzero(changed):
        require({left, right} <= {"old", "other", "rejected"})
        # Published direction is near minus start, for the indicator of old use.
        sign = "None" if "rejected" in (left, right) else str(int(right == "old") - int(left == "old"))
        pair = (int(left == "other"), int(right == "other"))
        bins[pair] += count
        directions.setdefault(sign, set()).add(pair)
    if missing:
        (sign,) = [k for k, v in grid["None"].items() if v]
        options = directions.get(sign, set())
        require(len(options) == 1)
        (pair,) = options
        a, b, _ = missing[0]
        bins[pair] -= 1
        bins[pair[0] * (a == "old"), pair[1] * (b == "old")] += 1
    return low_pair(bins, n)


def v69_overlap(grid, n):
    """Intersect the stable and changed success masks before counting."""
    counts = Counter()
    for stable, row in zip(MASKS, grid, strict=True):
        for changed, amount in zip(MASKS, row, strict=True):
            mask = tuple(a*b for a, b in zip(stable, changed, strict=True))
            counts[mask] += amount
    edges = {}
    for i, j in ((0, 1), (2, 1)):
        pairs = Counter()
        for mask, amount in counts.items():
            pairs[mask[i], mask[j]] += amount
        edges[PLACES[i]] = low_pair(pairs, n)
    return edges, sum(v for mask, v in counts.items() if any(mask))


def cost(cell, price, n):
    counts = cell["counts"]
    require(not counts["unknown"] and not counts["absent"])
    cheap, dear = ("old", "other") if price == "stable" else ("other", "old")
    low, high, refused = counts[cheap], counts[dear], counts["rejected"]
    require(low + high + refused == n)
    require(cell["delivered_cost"] == 22*low + 34*high)
    return dict(low=low, paid=cell["delivered_cost"]+cell["rejected_cost"], missed=refused)


def profile(cells, edges, n):
    both = {key: pair["left"] for key, pair in edges.items()}
    require(len({pair["right"] for pair in edges.values()}) == 1)
    both["near"] = next(iter(edges.values()))["right"]
    policies = {}
    for layout, together in both.items():
        costs = {p: cost(cells[p][layout], p, n) for p in PRICES}
        a, b = (costs[p]["low"] for p in PRICES)
        require(max(0, a+b-n) <= together <= min(a, b))
        policies[layout] = dict(both_low=together, **costs)
    return dict(layouts=policies, moves_to_near=edges)


def self_limits(procedure, n, ceiling):
    """Compare empirical maxima, never choose a layout for a future order."""
    layouts = procedure["layouts"]
    best = max(k["both_low"] for k in layouts.values())
    # No tariff-specific pair of layouts can beat its smaller marginal.
    # If a fixed layout attains this bound it also solves the relaxed problem.
    relaxed = min(max(k[p]["low"] for k in layouts.values()) for p in PRICES)
    require(best == relaxed and best <= ceiling <= n)
    return dict(best_fixed=best, one_layout_per_tariff=relaxed,
                hindsight_per_history=ceiling, histories=n)


def older():
    summary = context.decode(OLD.read_bytes(), synthetic=False)["data"]["summary"]
    n = summary["histories"]
    arms = {}
    for material in ARMS:
        data = {p: summary["by_price"][p]["arms"][material] for p in PRICES}
        edges = {}
        for start in STARTS:
            stable, changed = (data[p]["moves"][start+"_minus_near"]["transitions"]
                               for p in PRICES)
            grid = summary["stable_by_changed"][material][start]
            edges[start] = v68_overlap(stable, changed, grid, n)
        arms[material] = profile({p: data[p]["layouts"] for p in PRICES}, edges, n)

    # Every near high is high at both other layouts. The union of
    # early and near already attains the resulting all-layout ceiling.
    self_changed = summary["by_price"]["changed"]["arms"]["procedure"]
    high = self_changed["layouts"]["near"]["counts"]["old"]
    for start in STARTS:
        moves = self_changed["moves"][start+"_minus_near"]["transitions"]
        require(moves["old"]["old"] == high)
    ceiling = arms["procedure"]["moves_to_near"]["early"]["either_layout"]
    require(ceiling == n - high)
    return dict(arms=arms, self_limits=self_limits(arms["procedure"], n, ceiling))


def newer():
    data = order.decode(NEW.read_bytes(), synthetic=False)["data"]
    checked = review(data)["science"]
    require(checked["eligible"] == 36 and checked["observed"] == 432)
    layers = {}
    for control in STRATA:
        result = checked["by_control"][control]
        n = result["eligible"]
        require(n == 18)
        arms = {}
        for role in ("procedure", "comparator"):
            paired = data["layers"][control][role]["low_by_price"]
            edges, ceiling = v69_overlap(paired, n)
            cells = {p: result[role]["prices"][p]["cells"] for p in PRICES}
            arms[control if role == "comparator" else role] = profile(cells, edges, n)
            if role == "procedure":
                self_ceiling = ceiling
        layers[control] = dict(arms=arms, self_limits=self_limits(arms["procedure"], n, self_ceiling))
    return layers


def difference(panel, left, right):
    """Left minus right. Loss = constant + change_share * slope, affine in L."""
    def bill(choice, price):
        arm, layout = choice
        entry = panel["arms"][arm]["layouts"][layout][price]
        return Loss(entry["paid"], entry["missed"])

    stable, changed = (bill(left, p) - bill(right, p) for p in PRICES)
    slope = changed - stable
    return dict(stable=[stable.bill, stable.unfilled], changed=[changed.bill, changed.unfilled],
                change_slope=[slope.bill, slope.unfilled])


def compare(panel, alternatives):
    choice = ("procedure", "near")
    panel["self_near_minus"] = {
        a+"/"+l: difference(panel, choice, (a, l)) for a, l in alternatives
    }
    # Nonnegative extra fee AND nonnegative extra missed deliveries
    # at both tariffs suffice to certify a weak overall cost minimum.
    plans = [(a, l) for a, row in panel["arms"].items() for l in row["layouts"]]
    def cheapest(plan):
        for other in plans:
            delta = difference(panel, plan, other)
            if any(max(delta[p]) > 0 for p in PRICES):
                return False
        return True

    panel["cost_minima_all_mixtures_and_penalties"] = [
        a+"/"+l for a, l in plans if cheapest((a, l))
    ]
    return panel


def calculate():
    prior = compare(older(), [("facts", "compact"), ("facts", "near"),
                              ("procedure", "compact"), ("procedure", "early")])
    holdout = newer()
    for control in STRATA:
        compare(holdout[control], [(control, "near"), (control, "after"), ("procedure", "early")])
    return dict(v68=prior, v69_by_control=holdout)


if __name__ == "__main__":
    print(json.dumps(calculate(), indent=2, sort_keys=True))
