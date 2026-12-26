"""Synthetic information available before one two-stream decision. Standard library only."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from fractions import Fraction
from itertools import product

PAIRS = range(4)  # east is the high bit
SIDES = (2, 1)
MASKS = {"none": 0, "east": 2, "west": 1, "both": 3}
WEIGHTS = (1, 1, 1, 1)  # neither changed, west, east, both


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


@dataclass(frozen=True)
class World:
    old: int
    request: int
    probes: int
    target: int

    def __post_init__(self):
        check(all(type(x) is int and x in PAIRS for x in (
            self.old, self.request, self.probes, self.target)), "Unknown two-side value")

    @property
    def change(self):
        return self.target ^ self.old

    @property
    def binding(self):
        # On each side a binary request is mapped to an action by a bijection.
        return self.request ^ self.target

    def cards(self, mask):
        check(type(mask) is int and mask in PAIRS, "Unknown card set")
        return tuple((side, int(bool(self.probes & side)),
                      int(bool((self.probes ^ self.binding) & side)))
                     for side in SIDES if mask & side)


def combine(request, cards):
    """Solve from the two shown examples without using any hidden field."""
    check(request in PAIRS and tuple(c[0] for c in cards) == SIDES, "Two sides required")
    answer = 0
    for side, observed, action in cards:
        check(observed in (0, 1) and action in (0, 1), "Invalid card")
        answer += side * (int(bool(request & side)) ^ observed ^ action)
    return answer


@dataclass(frozen=True)
class Design:
    name: str
    counts: tuple[int, int, int, int] = WEIGHTS
    cue: str = "none"
    recipe: bool = True
    mappings: str = "independent"

    def __post_init__(self):
        check(len(self.counts) == 4 and any(self.counts)
              and all(type(x) is int and x >= 0 for x in self.counts), "Invalid weights")
        check(self.mappings in ("independent", "shared", "sorted"), "Unknown mapping")
        check(self.cue in ("none", "stable", "count", "which", "reference",
                           "writer", "joint", "east_old", "old_view"), "Unknown cue")

    def worlds(self):
        for values in product(PAIRS, repeat=4):
            w = World(*values)
            if self.mappings == "shared" and w.binding not in (0, 3):
                continue
            if self.mappings == "sorted" and w.binding != 0:
                continue
            if mass := self.counts[w.change]:
                yield w, mass

    def view(self, w, mask):
        extra = None
        if self.cue == "stable":
            extra = w.change == 0
        elif self.cue == "count":
            extra = w.change.bit_count()
        elif self.cue == "which":
            extra = w.change
        elif self.cue == "reference":
            extra = w.target ^ 2  # a disclosed reference known to differ on the east
        elif self.cue == "writer":
            extra = int(bool(w.binding & 2))  # synthetic writer group predicts the east mapping
        elif self.cue == "joint":
            extra = (w.probes, w.probes ^ w.binding)  # a full worked example
        elif self.cue == "east_old":
            extra = w.old & 2  # one old action, no west field
        elif self.cue == "old_view":
            extra = w.old ^ w.binding  # former request under today's mapping
        return w.request, w.old if self.recipe else None, extra, w.cards(mask)


DESIGNS = (
    Design("balanced"),
    Design("hidden_recipe", recipe=False),
    Design("one_change_hidden", (0, 1, 1, 0), recipe=False),
    Design("one_change_shown", (0, 1, 1, 0)),
    Design("one_change_partial", (0, 1, 1, 0), cue="east_old", recipe=False),
    Design("only_stable_or_one", (1, 1, 1, 0)),
    Design("half_stable_or_one", (2, 1, 1, 0)),
    Design("half_stable_all", (3, 1, 1, 1)),
    Design("stable_tag", cue="stable"),
    Design("distance_tag", cue="count"),
    Design("side_tag", cue="which"),
    Design("reference_edit", cue="reference"),
    Design("linked_writer", cue="writer"),
    Design("complete_example", cue="joint"),
    Design("prior_request", cue="old_view"),
    Design("shared_mapping", mappings="shared"),
    Design("sorted_mapping", mappings="sorted"),
)


def groups(design, mask):
    """All indistinguishable worlds get the same prediction. Pool equal inputs first."""
    cells = defaultdict(Counter)
    for w, mass in design.worlds():
        cells[design.view(w, mask)][w.target] += mass
    check(cells, "Empty design")
    return cells


def limits(cells):
    sizes = Counter(len(c) for c in cells.values())
    total = sum(sum(c.values()) for c in cells.values())
    hits = sum(max(c.values()) for c in cells.values())
    known = sum(sum(c.values()) for c in cells.values() if len(c) == 1)
    return dict(inputs=len(cells), mass=total, **{"size_" + str(k): sizes[k] for k in range(1, 5)},
                resolved=str(Fraction(known, total)), optimum=str(Fraction(hits, total)))


def profile(design):
    return {name: limits(groups(design, mask)) for name, mask in MASKS.items()}


def flags(rows):
    necessary = all(rows[name]["size_" + str(size)] == rows[name]["inputs"]
                    for name, size in zip(MASKS, (4, 2, 2, 1), strict=True))
    balanced = necessary and [rows[n]["optimum"] for n in MASKS] == ["1/4", "1/2", "1/2", "1"]
    return necessary, balanced


def channels():
    rows = []
    for design in DESIGNS:
        points = profile(design)
        necessary, balanced = flags(points)
        for name, stats in points.items():
            rows.append(dict(design=design.name, cards=name, **stats,
                             necessary=int(necessary), balanced=int(balanced)))
    return rows


def supports():
    rows = []
    for code in range(1, 16):
        counts = tuple((code >> i) & 1 for i in PAIRS)
        points = profile(Design("subset", counts))
        necessary, balanced = flags(points)
        rows.append(dict(neither=counts[0], west=counts[1], east=counts[2], both=counts[3],
                         necessary=int(necessary), balanced=int(balanced),
                         **{k + "_best": v["optimum"] for k, v in points.items()}))
    return rows


def balance():
    """Finite cross-check of the equal-frequency condition on strictly positive counts."""
    rows = []
    for counts in product(range(1, 4), repeat=4):
        points = profile(Design("frequency", counts))
        necessary, balanced = flags(points)
        rows.append(dict(neither=counts[0], west=counts[1], east=counts[2], both=counts[3],
                         stable_share=str(Fraction(counts[0], sum(counts))),
                         necessary=int(necessary), balanced=int(balanced),
                         **{k + "_best": v["optimum"] for k, v in points.items()}))
    return rows
