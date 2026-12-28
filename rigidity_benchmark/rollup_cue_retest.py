"""Secondary v65 repeatability counts for the 192 unchanged v64 inputs.

Use only separately authenticated main35 checkpoints after both reconstructions.
No earlier reply substitutes for a fresh decision. No hypothesis test or score
depends on this report.
"""

from collections import Counter
from itertools import product

from research.build_reuse import canonical
from .awm64_transitions import signature
from .rollup_cue_design import ARMS, DECISIONS, allocate, assignment
from .rollup_cue_mirrors import category
from .rollup_cue_score import COMPARISONS
from .rollup_cues import CELLS, _observed
from .schedule_offers import require


CHOICE = ("old", "alternative", "miss")
STRICT = ("harm", "benefit", "both_adjust", "both_repeat", "miss", "outside")
REPEAT = ("both", "earlier_only", "later_only", "neither", "outside_or_miss")
DIRECTION = ("letter", "row", "tie", "incomplete_delivery")
CONFLICT = tuple(c for c in CELLS if c[1] != c[2])


def _matrix(pairs, rows, columns):
    counts = Counter(pairs)
    require(sum(counts.values()) == 32 and set(counts) <= set(product(rows, columns)))
    return [[counts[a, b] for b in columns] for a in rows]


def _overlap(pairs, labels, event):
    matrix = _matrix(pairs, labels, labels)
    k = labels.index(event)
    before, after = sum(matrix[k]), sum(row[k] for row in matrix)
    return dict(table=matrix, event=event, earlier=before, later=after, repeated=matrix[k][k],
                earlier_only=before-matrix[k][k], later_only=after-matrix[k][k],
                possible_overlap=[max(0, before+after-32), min(before, after)])


def _controls(groups, previous):
    """Index only width two and the three common arms, using the old roster."""
    old = {row["slot"]: row for row in previous}
    require(len(old) == len(previous) == 1024)
    table = {}
    for g in groups:
        for item in g["sequence"]:
            slot, arm = item["slot"], item["arm"]
            require(slot in old)
            row = old.pop(slot)
            require(row["owner"] == g["owner"])
            if item["width"] == 2 and arm in ARMS:
                key = (g["owner"], arm, item["changed"])
                require(key not in table and isinstance(row["result"], dict))
                table[key] = _choice(_observed(g, (item["changed"], 0, 0), row["result"]))
    require(not old and set(table) == set(product(range(1, 33), ARMS, (False, True))))
    return table


def _fresh(by_owner, seed, rows):
    current = {row["slot"]: row for row in rows}
    require(len(current) == len(rows) == DECISIONS)
    table = {}
    for slot, owner, cell, arm in assignment(allocate(seed)):
        require(slot in current)
        row = current.pop(slot)
        require(canonical([row["owner"], row["cell"], row["arm"]]) == canonical([owner, list(cell), arm])
                and isinstance(row["result"], dict))
        table[owner, arm, cell] = _observed(by_owner[owner], cell, row["result"])
    require(not current and len(table) == DECISIONS)
    return table


def _choice(action):
    return {1: "old", -1: "alternative", 0: "miss"}[action[0]]


def _paired(table, owner, focus, ref):
    def at(price):
        return table[owner, ref, price], table[owner, focus, price]

    return signature(at(False), at(True))


def _recurrence(pair):
    if "outside" in pair or "miss" in pair:
        return "outside_or_miss"
    return {(True, True): "both", (True, False): "earlier_only",
            (False, True): "later_only", (False, False): "neither"}[pair[0] == "harm", pair[1] == "harm"]


def _direction(fresh, owner, focus, ref):
    # Only the four name-vs-row conflicts. Neither original display contributes.
    total = 0
    for cell in CONFLICT:
        x, y = fresh[owner, focus, cell], fresh[owner, ref, cell]
        if not x[0] or not y[0]:
            return "incomplete_delivery"
        sign = 1 if category(cell) == "letter_costly" else -1
        total += sign * (x[1] - y[1])
    return "letter" if total > 0 else "row" if total < 0 else "tie"


def retest(groups, seed, previous_rows, fresh_rows):
    """Compare two dates without pooling answers, with histories as the unit."""
    sources = {g["owner"]: g for g in groups}
    require(len(groups) == 32 and set(sources) == set(range(1, 33)))
    old = _controls(groups, previous_rows)
    fresh = _fresh(sources, seed, fresh_rows)
    new = {key: _choice(fresh[key[0], key[1], (key[2], 0, 0)]) for key in old}
    choices = {}
    for arm in ARMS:
        choices[arm] = {}
        for price, label in ((False, "original"), (True, "repriced")):
            pairs = [(old[i, arm, price], new[i, arm, price]) for i in sources]
            choices[arm][label] = _overlap(pairs, CHOICE, "old" if price else "alternative")

    contrasts = {}
    for focus, ref in COMPARISONS:
        pairs = [(_paired(old, i, focus, ref), _paired(new, i, focus, ref)) for i in sources]
        cross = [(_recurrence(pair), _direction(fresh, i, focus, ref))
                 for i, pair in zip(sources, pairs, strict=True)]
        contrasts[focus+"_vs_"+ref] = dict(strict=_overlap(pairs, STRICT, "harm"),
                                           repeat_by_conflict=_matrix(cross, REPEAT, DIRECTION))
    return dict(histories=len(sources), repeated_inputs=len(old), choices=choices, contrasts=contrasts,
                states=dict(choice=list(CHOICE), strict=list(STRICT),
                            repeat=list(REPEAT), conflict=list(DIRECTION)))
