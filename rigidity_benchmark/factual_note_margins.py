"""Planning checks for adding a workflow to a fixed record of old episodes."""
from argparse import ArgumentParser
from collections import Counter
from fractions import Fraction
from pathlib import Path

from .competing_visibility_outcomes import J
from .crossed_sensitivity import convolve, enumerate_tails, exact
from .receipt_conflict_control import OUTCOMES
from .receipt_visibility_outcomes import boundary
from .runner import save

N = 32
TARGET = "target"
OTHER = tuple(r for r in OUTCOMES if r not in (TARGET, J))


def margins(pairs):
    """One resolved stale pair per goal, episode facts first, then facts plus note."""
    cells = Counter()
    for pair in pairs:
        if (not isinstance(pair, (list, tuple)) or len(pair) != 2
                or any(r not in OUTCOMES for r in pair)):
            raise ValueError("Expected two settled product outcomes")
        cells[tuple(pair)] += 1
    n = sum(cells.values())
    if n != N:
        raise ValueError("The proposed comparison requires all 32 goals")
    into_j = cells[TARGET, J]
    from_j = cells[J, TARGET]
    other_in = sum(cells[r, J] for r in OTHER)
    other_out = sum(cells[J, r] for r in OTHER)
    lost = sum(cells[TARGET, r] for r in OTHER)
    rescued = sum(cells[r, TARGET] for r in OTHER)
    up, down = into_j + other_in, from_j + other_out
    return dict(n=n, note_only_j=up, facts_only_j=down, ties=n-up-down, excess_j=up-down,
                mean_excess_j=(up-down)/n, two_sided_p=float(exact(up+down, up)),
                lost_to_j=into_j, rescued_from_j=from_j,
                other_error_to_j=other_in, j_to_other_error=other_out,
                lost_to_other=lost, rescued_from_other=rescued,
                net_deliveries=from_j+rescued-into_j-lost,
                transitions={a: {b: cells[a, b] for b in OUTCOMES} for a in OUTCOMES})


def examples():
    """Same controls and J margins can mask opposite delivery changes."""
    i = "repeat"
    fixed = [(J, J)]*8
    cases = dict(loss=[(TARGET, J), (i, i), (i, i)],
                 flat=[(TARGET, TARGET), (i, J), (i, i)],
                 gain=[(TARGET, TARGET), (i, J), (i, TARGET)])
    return {k: margins(fixed+v*8) for k, v in cases.items()}


def limits():
    """Minimum attainable positive-direction two-sided p at each control count."""
    result = []
    for initial in range(N+1):
        room = N-initial
        best = min((exact(a+b, a) for a in range(room+1) for b in range(initial+1)
                    if a > b), default=None)
        result.append(dict(facts_j=initial, maximum_extra_j=room,
                           minimum_two_sided_p_for_increase=float(best) if best is not None else None))
    return result


def planning():
    scenarios = []
    for rate, direction in (("3/8", "3/4"), ("1/4", "9/10"), ("1/2", "4/5"), ("1/2", "9/10")):
        arguments = N, Fraction(rate), Fraction(direction)
        p = enumerate_tails(*arguments)
        if p != convolve(*arguments):
            raise ValueError("Inconsistent sensitivity calculations")
        scenarios.append(dict(discordance=rate, increase_given_discordance=direction,
                              probability_positive_at_two_sided_05=float(p)))
    return dict(synthetic=True, model_calls=0, n=N, examples=examples(), ceilings=limits(),
                minimum_note_only_j_given_discordance={str(m): boundary(m) for m in range(N+1)},
                illustrative_iid_scenarios=scenarios,
                scope="Hypothetical independent pairs only. Reused authors and files limit generalization.")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    save(parser.parse_args().output, planning())
