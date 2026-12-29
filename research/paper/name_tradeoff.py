"""Which unchanged-price losses can overlap repricing gains in v65?

Use anonymous edge counts on the eight displays, without joining histories.
The original display also has a v64 reanswer. Only that endpoint is varied.
"""
from fractions import Fraction
from itertools import product
import json

from research.paper.forced_accounts import require
from research.paper.retest_disagreement import RETEST, SELF, FACTS, comparison, load_reports
from rigidity_benchmark.rollup_cue_mirrors import category
from rigidity_benchmark.rollup_cue_public import verify_summary


def evidence():
    data, _ = load_reports()
    summary = json.loads((RETEST / "summary.json").read_bytes())
    verify_summary(summary)
    pair = comparison(SELF, FACTS)
    arms = summary["science"]["arms"]
    mirror = summary["descriptive_mirrors"]
    require(mirror["states"] == ["higher", "lower", "same", "nondelivery", "unknown"])
    parts = mirror["comparisons"][pair]
    # Each positive gap implies a self high. Every self high appears in
    # these cells, including none on jobs where the facts arm failed.
    cells = {}
    for changed, label in enumerate(("original", "repriced")):
        a = arms[SELF][label]
        require(a["observed"] == a["delivered"] == 128)
        total = 0
        for renamed, moved in product((0, 1), repeat=2):
            cell = changed, renamed, moved
            grid = parts[category(cell)]["original_by_repriced"]
            high = sum(row[0] for row in grid) if changed else sum(grid[0])
            cells[cell] = high
            total += high
        require(total == a["expensive"] and a["delivered_cost"] == 22*128 + 12*total)
    require(all(not k for (p, name, _), k in cells.items() if p == name))
    require(arms[FACTS]["original"]["expensive"] == 1 and
            arms[FACTS]["repriced"]["expensive"] == 0)
    # The sole high facts answer is outside all letter-vs-row conflicts.
    require(sum(parts["neither_costly"]["original_by_repriced"][1]) == 1)
    edges = summary["edges"][pair]
    name = edges["axes"]["name"]["complete"]
    row = edges["axes"]["position"]["complete"]
    require(name["joint"] == row["joint"] == 4*edges["complete"])
    # Every high has a distinct low neighbour across names. Equality proves
    # that the complete subset contains every high, hence every position flip.
    require(name["focus"]["flips"] == sum(cells.values()))
    patterns = summary["science"]["exact_patterns"][SELF]
    require(set(patterns) == {"cheap", "mixed", "letters"} and sum(patterns.values()) == 32)
    strict = data["contrasts"][pair]["strict"]
    warning = data["choices"][SELF]["repriced"]
    require(strict["later"] == warning["later"] == cells[1, 0, 0])
    require(warning["repeated"] == warning["earlier"])
    require(data["choices"][SELF]["original"]["earlier"] == 0)
    # All self highs are paired with a facts delivery on all eight displays.
    # On conflicts the direction is positive iff at least one self high occurs.
    require(data["states"]["repeat"][:3] == ["both", "earlier_only", "later_only"])
    require(data["states"]["conflict"] == ["letter", "row", "tie", "incomplete_delivery"])
    groups = data["contrasts"][pair]["repeat_by_conflict"]
    require(sum(groups[0]) + sum(groups[2]) == strict["later"])
    require(not groups[0][3] and not groups[2][3])
    return dict(
        sizes=[cells[1, 0, 0], cells[0, 1, 0], cells[1, 0, 1], cells[0, 1, 1]],
        union=32-patterns["cheap"], intersection=patterns["letters"],
        xv=parts["both_costly"]["original_by_repriced"][0][0],
        yu=parts["letter_costly"]["original_by_repriced"][0][0],
        x_in_y_or_u=groups[0][0] + groups[2][0],
        row_flips=row["focus"]["flips"], earlier_high=warning["earlier"],
    )


def overlaps(counts):
    """Bound |X intersect Y|, where X benefits after a price reversal, Y pays
    more at stable prices. U and V are the corresponding moved-row sets.

    Here Y intersect U equals the four-way intersection, hence is inside X
    and V. X union Y union U has one fewer member than the four-way union.
    This accounts for every member of V outside X.
    """
    x, y, u, v = counts["sizes"]
    both = counts["intersection"]
    require(counts["yu"] == both)
    xv = counts["xv"]
    covered = x + y + u - both - counts["x_in_y_or_u"]
    require(counts["union"] - covered == v - xv)
    # For fixed prices a row flip is exactly one high among two endpoints.
    # Thus |X & U| + |Y & V| is fixed. Only the three-way remainder varies.
    result = set()
    for yv in range(both, min(xv, y) + 1):
        for xu in range(both, min(x, u) + 1):
            if x + u + y + v - 2*(xu+yv) != counts["row_flips"]:
                continue
            xy = counts["x_in_y_or_u"] + both - xu
            if yv <= xy <= min(x, y):
                result.add(xy)
    require(result)
    return sorted(result)


def display_effects(counts):
    x, y, u, v = counts["sizes"]
    prior = counts["earlier_high"]
    common = overlaps(counts)

    def limits(numbers):
        return [min(numbers), max(numbers)]

    return dict(
        helped_at_both_prices=0, hurt_at_both_prices=0,
        helped_repriced_hurt_original=limits(common),
        helped_repriced_only=limits([x-t for t in common]),
        hurt_original_only=limits([y-t for t in common]),
        neither=limits([32-x-y+t for t in common]),
        with_equal_price_counts=dict(
            renamed_saved=12*(x-y), moved_saved=12*(x-u),
            renamed_saved_at_moved_rows=12*(u-v)),
        retest_from_original_display=dict(
            renamed_repriced_saved=[12*prior, 12*x],
            renamed_original_saved=-12*y,
            moved_repriced_saved=[12*(prior-u), 12*(x-u)],
            moved_original_saved=0,
            renamed_break_even_changed_share=[str(Fraction(y, y+x)), str(Fraction(y, y+prior))],
            renamed_equal_counts_saved=[12*(prior-y), 12*(x-y)]),
        fixed_moved_rows_renamed_break_even_changed_share=str(Fraction(v, v+u)),
    )


def calculate():
    counts = evidence()
    return dict(kind="v65_aggregate_name_price_intersection", histories=32, constraints=counts,
                **display_effects(counts))


if __name__ == "__main__":
    print(json.dumps(calculate(), indent=2, sort_keys=True))
