"""Paired visibility outcomes and synthetic checks. No provider calls."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from .receipt_conflict_control import OUTCOMES
from .runner import save
from .selective_score import exact


def paired_routes(pairs):
    """Each resolved pair is (shown, withheld). Never filter on publication."""
    matrix = Counter()
    diffs = []
    for pair in pairs:
        if (not isinstance(pair, (list, tuple)) or len(pair) != 2
                or any(item not in OUTCOMES for item in pair)):
            raise ValueError("One resolved outcome per display is required")
        shown, hidden = pair
        diffs.append(int(shown == "repeat") - int(hidden == "repeat"))
        matrix[shown, hidden] += 1
    test = exact(diffs)
    n = len(diffs)
    fixed = sum(matrix[k, "target"] for k in OUTCOMES if k != "target")
    lost = sum(matrix["target", k] for k in OUTCOMES if k != "target")
    return dict(pairs=n, shown_only=test["gains"], withheld_only=test["losses"],
                ties=test["ties"], repeat_net=sum(diffs),
                repeat_rate_difference=sum(diffs)/n if n else None,
                two_sided_p=test["two_sided_p"],
                delivery_gained_by_hiding=fixed, delivery_lost_by_hiding=lost,
                delivery_net_by_hiding=fixed-lost, repeat_to_target=matrix["repeat", "target"],
                transitions={s: {h: matrix[s, h] for h in OUTCOMES} for s in OUTCOMES})


def boundary(m):
    """Minimum majority among m discordances reaching the two-sided .05 cutoff."""
    for k in range(m//2+1, m+1):
        if exact([1]*k + [-1]*(m-k))["two_sided_p"] <= .05:
            return k
    return None


def examples():
    """All scenarios share the same 32 visible outcomes and primary effect."""
    always = [("repeat", "repeat")]*16
    cases = {}
    for name, replacement, other in (
        ("repair", "target", "target"),
        ("trade_errors", "opposite", "target"),
        ("no_publication", "absent", "target"),
        ("direct_and_lose", "direct", "absent"),
    ):
        pairs = always + [("repeat", replacement)]*8 + [("target", other)]*8
        cases[name] = paired_routes(pairs)
    return dict(synthetic=True, model_calls=0, unit="one fixed world, history held fixed",
                order=["shown", "withheld"], cases=cases,
                min_majority_by_discordances=[boundary(m) for m in range(33)])


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    save(parser.parse_args().output, examples())
