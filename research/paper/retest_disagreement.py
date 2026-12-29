"""Compare cross-material and same-material reanswers using public v65 tables.

This is a finite, descriptive calculation. A history contributes two rounds,
not two independent samples. No model input or individual record is needed.
"""
from collections import Counter
from fractions import Fraction
import json

from research.paper.forced_accounts import SOURCE, require
from rigidity_benchmark.rollup_cue_retest_audit import audit_retest

RETEST = SOURCE.parent / "release-v65-rollup-relabel"
SELF, RULE, FACTS = "procedure", "awm_rule", "facts"
CONTRASTS = ((SELF, FACTS), (SELF, RULE), (RULE, FACTS))
# Left and right high-price indicators given that both initially chose A
# and both delivered after the price reversal.
CODES = {"harm": (1, 0), "benefit": (0, 1), "both_adjust": (0, 0), "both_repeat": (1, 1)}


def comparison(left, right):
    return left + "_vs_" + right


def load_reports():
    raw = json.loads((SOURCE / "main-aggregates.json").read_bytes())
    require(raw["study"] == SOURCE.name and raw["synthetic"] is False)
    baseline = raw["models"]["gemini-3.5-flash-lite"]

    def get(name):
        return json.loads((RETEST / (name + ".json")).read_bytes())

    data, transitions = get("retest"), get("transitions")
    require(audit_retest(data, baseline, get("summary")) == transitions)
    require(data["histories"] == 32 and data["repeated_inputs"] == 192)
    require(data["states"]["choice"] == ["old", "alternative", "miss"])
    return data, transitions


def joint_choices(data, transitions, pair):
    """Anonymous counts of the two rounds' (left, right) choices."""
    labels = data["states"]["strict"]
    grid = data["contrasts"][pair]["strict"]["table"]
    out = Counter()
    for a, row in zip(labels, grid, strict=True):
        for b, n in zip(labels, row, strict=True):
            if a in CODES and b in CODES and n:
                out[CODES[a] + CODES[b]] += n
    require(out.total() == transitions[pair]["comparable_both"])
    return out


def common_support(data, transitions):
    """Intersect all three materials without matching any individual records."""
    n = data["histories"]
    tables = {pair: joint_choices(data, transitions, comparison(*pair)) for pair in CONTRASTS}
    # Self has complete baseline and repriced deliveries. Thus the first two
    # pairwise supports are exactly the eligibility sets of the controls.
    p = data["choices"][SELF]
    require(p["original"]["table"][0][0] == n)
    require(sum(sum(row[:2]) for row in p["repriced"]["table"][:2]) == n)
    common = tables[RULE, FACTS].total()
    eligible = {arm: tables[SELF, arm].total() for arm in (RULE, FACTS)}
    require(sum(eligible.values()) - common == n)  # disjoint excluded sets
    for arm in (FACTS, RULE):
        table = tables[SELF, arm]
        cells = data["choices"][arm]["repriced"]["table"]
        # For each material ALL high choices appear inside each applicable
        # pair's eligible set. Every control high coincides with a self high.
        for i, source in enumerate((p["repriced"]["table"], cells)):
            for offset, margin in ((0, sum(source[0])), (2, sum(row[0] for row in source))):
                require(sum(k[i+offset]*count for k, count in table.items()) == margin)
        require(all(a >= b and c >= d for a, b, c, d in table))
        # Hence the eligible-but-not-common rows must all be cheap in both rounds.
        table[0, 0, 0, 0] -= eligible[arm] - common
        require(table[0, 0, 0, 0] >= 0 and table.total() == common)
    for pair, table in tables.items():
        for i, arm in enumerate(pair):
            source = data["choices"][arm]["repriced"]["table"]
            require(sum(count for k, count in table.items() if k[i] and k[i+2]) == source[0][0])
            require(sum(count for k, count in table.items() if k[i] or k[i+2]) ==
                    sum(source[0]) + sum(row[0] for row in source[1:]))
    return tables, eligible


def all_low_endpoint(table, pair, data):
    """All 32 histories. A 1 now means 'no low-price delivery', including rejection."""
    expanded = table.copy()
    n = data["histories"]
    for i, arm in enumerate(pair):
        matrix = data["choices"][arm]["repriced"]["table"]
        # Outside the common set all deliveries are low. A repriced rejection
        # can occur for at most one material on such a history, since exclusions
        # are disjoint and self always delivers.
        require(matrix[0][2] == matrix[2][0] == 0)
        for early, late in ((1, 0), (0, 1), (1, 1)):
            count = matrix[1+early][1+late]
            if count:
                marks = [0]*4
                marks[i], marks[i+2] = early, late
                expanded[tuple(marks)] += count
    require(expanded.total() <= n)
    expanded[0, 0, 0, 0] += n - expanded.total()
    return expanded


def compare(table):
    """Score the two diagonals of the material-by-round comparison."""
    within_left = within_right = cross_forward = cross_back = 0
    same_left = same_right = reverse = least = most = 0
    for (a, b, c, d), count in table.items():
        require(all(x in (0, 1) for x in (a, b, c, d)) and count >= 0)
        within_left += count*(a != c)
        within_right += count*(b != d)
        cross_forward += count*(a != d)
        cross_back += count*(b != c)
        same_left += count*(a > b and c > d)
        same_right += count*(a < b and c < d)
        reverse += count*((a-b)*(c-d) < 0)
        least += count*(min(a, c) - max(b, d))
        most += count*(max(a, c) - min(b, d))
    within = within_left + within_right
    cross = cross_forward + cross_back
    require(cross - within == 2*(same_left + same_right - reverse))
    return dict(
        histories=table.total(), comparison_slots=2*table.total(),
        same_material_disagreements=[within_left, within_right], within=within,
        cross_material_disagreements=[cross_forward, cross_back], cross=cross,
        rate_difference=str(Fraction(cross-within, 2*table.total())),
        persistently_left_only=same_left, persistently_right_only=same_right,
        reversed=reverse, net_left_excess_under_arbitrary_answer_selection=[least, most],
    )


def calculate():
    data, transitions = load_reports()
    common, eligible = common_support(data, transitions)
    result = {}
    for pair, table in common.items():
        stats = compare(table)
        # Both prices are known on this support. Refusals in the second
        # analysis do not get an invented price.
        stats["net_fee_under_arbitrary_answer_selection"] = [
            12*x for x in stats["net_left_excess_under_arbitrary_answer_selection"]]
        result[comparison(*pair)] = dict(
            pair_eligible=transitions[comparison(*pair)]["comparable_both"],
            common_expensive=stats,
            all_without_low_delivery=compare(all_low_endpoint(table, pair, data)),
        )
    return dict(kind="v64_v65_repeated_input_disagreement", histories=data["histories"],
                identical_input_pairs=data["repeated_inputs"],
                control_eligibility=eligible, contrasts=result)


if __name__ == "__main__":
    print(json.dumps(calculate(), indent=2, sort_keys=True))
