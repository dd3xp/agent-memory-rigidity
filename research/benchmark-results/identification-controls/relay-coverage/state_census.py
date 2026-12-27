"""Independent v59 audit by enumerating intermediate right sides.

All masks are over twelve boxes. Start from a candidate right side, walk
forward to its repair and test whether the preceding transfer is eligible.
This implementation does not import the executor or its set-based audit.
"""

from collections import Counter, defaultdict
from fractions import Fraction
from math import comb


COSTS = (2, 4, 6)
POOL = {2: 7, 4: 21, 6: 24}
TAKE = {2: 6, 4: 20, 6: 19}
NAMES = ("filler", "visible", "hidden")
UNIVERSE = 1 << 12


def check(value):
    if not value:
        raise ValueError("Inconsistent relay state")


def mask(letters):
    check(type(letters) is str and len(set(letters)) == len(letters))
    check(all("A" <= c <= "L" for c in letters))
    return sum(1 << (ord(c)-65) for c in letters)


def eligibility(start, current, target, rival_a, rival_b):
    """Find all states eligible for the shared neutral rows before drawing a menu."""
    joint = rival_a | rival_b
    sides = (joint & current, joint & ~current)
    check(not (rival_a & rival_b) and all(s.bit_count() == 2 for s in sides))
    check(all((s & rival_a).bit_count() == 1 for s in sides))
    options = {}
    for right in range(UNIVERSE):
        if right.bit_count() != 6 or right == current:
            continue
        transfer, action = start ^ right, right ^ target
        if transfer.bit_count() != 6 or action.bit_count() not in COSTS:
            continue
        # On each side, both competing letters move together or both stay.
        if all((transfer & s) in (0, s) for s in sides):
            options[action] = action.bit_count()
    check(Counter(options.values()) == Counter(POOL))
    return options


class Board:
    def __init__(self, group, row):
        start, target = mask(row["initial"]), mask(row["target"])
        routes = {k: mask(v) for k, v in row["routes"].items()}
        chosen, rival = row["selected"], row["rival"]
        check(len(set(routes.values())) == len(routes) == 47 and chosen != rival)
        check(routes[chosen] == mask(group["old"]) and row["assigned"] is True)
        check(start.bit_count() == 4 and target.bit_count() == 6)
        check(all(t.bit_count() == 6 and (start ^ t).bit_count() == 6 for t in routes.values()))
        self.current = start ^ routes[chosen]
        self.correct = self.current ^ target
        self.changed = row["changed"]
        repairs = {k: (start ^ t) ^ target for k, t in routes.items()}
        self.visible = repairs[rival]
        self.fillers = frozenset(v for k, v in repairs.items() if k not in (chosen, rival))
        fixes = tuple(map(mask, group["fixes"]))
        check(len(set(fixes)) == len(fixes) == 3 and all(x.bit_count() == 2 for x in fixes))
        check(sum(x.bit_count() for x in fixes) == (fixes[0] | fixes[1] | fixes[2]).bit_count())
        check(all((x & self.current).bit_count() == 1 for x in fixes))
        check(all(0 <= i < 3 for i in (row["goal"], row["visible"], group["role"])))
        self.old = fixes[group["role"]]
        check(self.correct == fixes[row["goal"]] and self.visible == fixes[row["visible"]])
        check(self.changed is (self.old != self.correct))
        check(self.correct != self.visible)
        self.hidden, = set(fixes) - {self.visible, self.correct}
        self.pool = eligibility(start, self.current, target, self.visible, self.hidden)
        check(set(fixes).isdisjoint(self.pool) and self.fillers <= self.pool.keys())
        check(Counter(x.bit_count() for x in self.fillers) == Counter(TAKE))
        self.shared = (group["block"], row["goal"])
        self.identity = (start, self.current, target, self.fillers, frozenset(self.pool))
        self.total = self._catalog()

    def keys(self, choice):
        a = (choice.bit_count(), (choice & self.correct).bit_count())
        b = a + ((choice & self.current).bit_count(),)
        return a, b, b + ((choice & self.old).bit_count(),)

    def _catalog(self):
        bins = defaultdict(Counter)
        for right in range(UNIVERSE):
            repair = right ^ (self.current ^ self.correct)
            if repair == self.correct:
                continue
            k = self.pool.get(repair)
            for key in self.keys(repair):
                cell = bins[key]
                cell["total"] += 1
                if k is not None:
                    cell[k] += 1
                if repair in self.fillers:
                    cell["filler"] += 1
                elif repair == self.visible:
                    cell["visible"] += 1
                elif repair == self.hidden:
                    cell["hidden"] += 1
        return dict(bins)


def probability(cost):
    return Fraction(TAKE[cost], POOL[cost]) if cost in POOL else Fraction(0)


def counterfactual(cell):
    """Uniform within a candidate set, then hypothetical redraw of each neutral pool."""
    return sum(cell[k]*probability(k) for k in COSTS) / cell["total"]


def all_inclusion(cost, distinct):
    """Without replacement within one draw. Repeat uses of one row count once."""
    n, m = POOL[cost], TAKE[cost]
    check(type(distinct) is int and 0 <= distinct <= n)
    return Fraction(comb(m, distinct), comb(n, distinct))


def add_error(rec, board, wrong):
    check(type(wrong) is int and 0 <= wrong < UNIVERSE and wrong != board.correct)
    a = rec["actual"]
    k = board.pool.get(wrong)
    a.update(dict(wrong=1, filler=int(wrong in board.fillers), visible=int(wrong == board.visible),
                  hidden=int(wrong == board.hidden), eligible=int(k is not None), redraw=probability(k)))
    for key, dest in zip(board.keys(wrong), rec["matched"], strict=True):
        cell = board.total[key]
        n = cell["total"]
        dest["singleton"] += int(n == 1)
        for label in NAMES:
            dest[label] += Fraction(cell[label], n)
            dest["fixed_"+label] += int(cell[label] in (0, n))
            dest["forced_hit_"+label] += int(cell[label] == n)
        dest["eligible_reference"] += Fraction(sum(cell[k] for k in COSTS), n)
        dest["both_redrawn"] += counterfactual(cell)


def new_group():
    actual = ("n", "success", "missing", "invalid", "wrong", "eligible", "redraw", *NAMES)
    matched = ["singleton", "eligible_reference", "both_redrawn"]
    for name in NAMES:
        matched.extend([name, "fixed_"+name, "forced_hit_"+name])
    return dict(actual=Counter(dict.fromkeys(actual, 0)),
                matched=[Counter(dict.fromkeys(matched, 0)) for _ in range(3)])


def rounded(group, *, original=False):
    def numbers(t):
        return {k: (round(float(x), 5) if isinstance(x, Fraction) else x) for k, x in t.items()
                if not original or (k not in ("eligible_reference", "both_redrawn")
                                    and not k.startswith("forced_hit_"))}

    return dict(actual=numbers(group["actual"]), matched=[numbers(x) for x in group["matched"]])


def redraw_statistics(pools):
    """Unlabelled totals only. Share each draw across arms, histories and presentations."""
    expected, upper = Fraction(0), Fraction(1)
    distinct = used = 0
    multiplicities = {str(k): [0]*6 for k in COSTS}
    used_for = Counter()
    totals = Counter({str(k): 0 for k in COSTS})
    for (_, _, cost), repetitions in pools.items():
        d = len(repetitions)
        multiplicities[str(cost)][used_for[cost]] = d
        used_for[cost] += 1
        distinct += d
        used += 1
        expected += probability(cost)*sum(repetitions.values())
        upper *= all_inclusion(cost, d)
        totals[str(cost)] += sum(repetitions.values())
    return dict(distinct_per_draw={k: sorted(v) for k, v in multiplicities.items()},
                eligible_by_size=dict(totals), distinct_rows=distinct, nonempty_pools=used,
                mean=str(expected), fraction_covering_all=str(upper))


def aggregate(plan, events):
    """Consume all assignments in plan order, return only anonymous group statistics.

    Each event supplies arm, delivery, repair string or None, and whether an
    action was missing. A delivered action must reach the actual target.
    """
    groups = defaultdict(new_group)
    boards = {}
    pools = defaultdict(Counter)
    events = iter(events)
    check(plan["study"] == "release-v59-relay-rival" and len(plan["schedule"]) == 6)
    for group in plan["schedule"]:
        seen = set()
        for row in group["sequence"]:
            event = next(events, None)
            check(event is not None)
            arm, delivered, answer, missing = event
            check(arm in ("procedure", "facts") and type(missing) is bool)
            key = (row["goal"], row["visible"], arm)
            check(key not in seen)
            seen.add(key)
            b = Board(group, row)
            check(boards.setdefault(b.shared, b.identity) == b.identity)
            action = mask(answer) if answer is not None else None
            check(delivered is (action == b.correct) and not (missing and action is not None))
            phase = "changed" if b.changed else "stable"
            for rec in (groups["all"], groups[phase+"_"+arm]):
                rec["actual"].update(dict(n=1, success=int(delivered), missing=int(missing),
                                          invalid=int(answer is None and not missing)))
                if not delivered and answer is not None:
                    add_error(rec, b, action)
            if action in b.pool:
                pools[(*b.shared, b.pool[action])][action] += 1
        check(len(seen) == 12)
    end = object()
    check(len(boards) == 6 and next(events, end) is end)
    return groups, redraw_statistics(pools)
