"""State-only controls for the synthetic v59 graph, separate from the original outcomes."""

from collections import Counter, defaultdict
from fractions import Fraction
from itertools import product
from math import comb
from pathlib import Path
import runpy

census = runpy.run_path(str(Path(__file__).with_name("state_census.py")))
Board, mask, check = (census[n] for n in ("Board", "mask", "check"))
BITS = tuple(1 << i for i in range(12))


def blind_choices(start, current):
    """Exchange two boxes that were both on the right before the assigned move."""
    stayed = [x for x in BITS if x & start & current]
    left = [x for x in BITS if x & start & ~current]
    check(len(stayed) == len(left) == 2)
    return tuple(x | y for x, y in product(stayed, left))


def classes(*states):
    groups = defaultdict(int)
    for x in BITS:
        groups[tuple(bool(x & s) for s in states)] |= x
    return tuple(groups.values())


def reference(board, partition):
    """Permute box names only within classes. Count each distinct repair once."""
    counts = defaultdict(Counter)
    for action in range(1 << 12):
        if action == board.correct:
            continue
        key = signature(action, partition)
        cell = counts[key]
        cell["n"] += 1
        cell["eligible"] += int(action in board.pool)
        cell["filler"] += int(action in board.fillers)
        cell["visible"] += int(action == board.visible)
        cell["hidden"] += int(action == board.hidden)
    for key, cell in counts.items():
        size = 1
        for block, choice in zip(partition, key, strict=True):
            size *= comb(block.bit_count(), choice)
        check(cell["n"] == size)
    return dict(counts)


def signature(answer, partition):
    return tuple((answer & s).bit_count() for s in partition)


def record(dest, cell):
    n = cell["n"]
    dest["n"] += 1
    dest["singleton"] += int(n == 1)
    for k in ("eligible", "filler", "visible", "hidden"):
        dest[k] += Fraction(cell[k], n)
        dest["forced_hit_"+k] += int(cell[k] == n)
        dest["forced_miss_"+k] += int(cell[k] == 0)


def condition(plan, answers):
    """Pool all valid errors. None means unanswered or invalid, empty string is valid."""
    answers = iter(answers)
    result = dict(state=Counter(), state_and_practice=Counter())
    for group in plan["schedule"]:
        for row in group["sequence"]:
            answer = next(answers)
            board = Board(group, row)
            if answer is None or mask(answer) == board.correct:
                continue
            common = (mask(row["initial"]), board.current, mask(row["target"]))
            for name, extra in (("state", ()), ("state_and_practice", (board.old,))):
                parts = classes(*common, *extra)
                record(result[name], reference(board, parts)[signature(mask(answer), parts)])
    end = object()
    check(next(answers, end) is end)
    return {name: {k: round(float(x), 5) if isinstance(x, Fraction) else x
                   for k, x in counts.items()} for name, counts in result.items()}


def policies(board, start, menu):
    """Both policies try the same blind exchange. Only one checks the other rows."""
    choice = blind_choices(start, board.current)[0]
    return choice, choice if choice in menu else board.correct


def synthetic(board, start):
    """Construct two rival variants and one separate fixed-row intervention.

    Keep the assigned route. Keep all 4 blind exchanges in the first two menus.
    On the third menu replace only the first blind exchange's transfer, at cost 2.
    Menus contain repair masks, bijective with transfers on a fixed board.
    """
    choices = blind_choices(start, board.current)
    check(all(board.pool[x] == 2 for x in choices))
    eligible = {x for x in board.pool if x.bit_count() == 2}
    rest = sorted(eligible - set(choices))
    check(len(rest) == 3)
    neutral = (set(choices) | set(rest[:2]) | {x for x in board.fillers if x.bit_count() > 2})
    first = neutral | {board.correct, board.visible}
    second = neutral | {board.correct, board.hidden}
    third = (first - {choices[0]}) | {rest[2]}
    for menu in (first, second, third):
        check(Counter(x.bit_count() for x in menu) == Counter({2: 8, 4: 20, 6: 19}))
    return first, second, third


def demonstration(plan):
    """Public synthetic inputs only. No observed decisions."""
    coverage = {}
    for group in plan["schedule"]:
        for row in group["sequence"]:
            b = Board(group, row)
            start = mask(row["initial"])
            choices = blind_choices(start, b.current)
            hits = len(b.fillers.intersection(choices))
            check(coverage.setdefault(b.shared, hits) == hits and hits in (3, 4))
            first, second, third = synthetic(b, start)
            check(first ^ second == {b.visible, b.hidden} and len(first ^ third) == 2)
            for menu in (first, second):
                a, c = policies(b, start, menu)
                check(a == c == choices[0] and a != b.correct)
            a, c = policies(b, start, third)
            check(a == choices[0] and c == b.correct)
    check(len(coverage) == 6)
    return dict(draws=6, blind_candidates=24, listed=sum(coverage.values()),
                synthetic_agreement_both=6, synthetic_divergence_on_replacement=6)
