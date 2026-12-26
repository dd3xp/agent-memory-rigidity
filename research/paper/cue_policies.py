"""Predict only the two arguments from observable symbols. No scoring key or task IDs."""

from collections import Counter
from dataclasses import dataclass
from itertools import permutations, product

Pair = tuple[str, str]


@dataclass(frozen=True)
class Example:
    views: Pair
    arguments: Pair


@dataclass(frozen=True)
class Screen:
    views: Pair
    operands: Pair
    requested: Pair
    successes: tuple[Example, ...]

    def __post_init__(self):
        for tokens in (self.views, self.operands):
            if len(tokens) != 2 or len(set(tokens)) != 2 or not all(tokens):
                raise ValueError("Expected two distinct symbols")
        self.check(self.requested, self.views)
        for record in self.successes:
            self.check(record.views, self.views)
            self.check(record.arguments, self.operands)

    @staticmethod
    def check(pair, alphabet):
        if len(pair) != 2 or not set(pair) <= set(alphabet):
            raise ValueError("Unknown or missing symbol")


def same_rank(screen, reverse=False):
    mapping = dict(zip(sorted(screen.views), sorted(screen.operands, reverse=reverse), strict=True))
    return tuple(mapping[v] for v in screen.requested)


def one_example(screen):
    """Use only the first successful example. Assume a binary bijection per side."""
    if not screen.successes:
        return None
    first = screen.successes[0]
    result = []
    for want, seen, old in zip(screen.requested, first.views, first.arguments, strict=True):
        other, = (op for op in screen.operands if op != old)
        result.append(old if want == seen else other)
    return tuple(result)


def combine_parts(screen):
    """Exclude every exact demonstration. Require positive evidence on both sides."""
    partial = [r for r in screen.successes if r.views != screen.requested]
    result = []
    for side, want in enumerate(screen.requested):
        match = next((r for r in partial if r.views[side] == want), None)
        if match is None:
            return None
        result.append(match.arguments[side])
    return tuple(result)


def predictions(screen):
    bank = screen.successes
    pairs = [r.arguments for r in bank]
    counts = Counter(pairs)
    return {
        "same_rank": same_rank(screen),
        "reverse_rank": same_rank(screen, reverse=True),
        "first": pairs[0] if pairs else None,
        "last": pairs[-1] if pairs else None,
        "frequent": max(pairs, key=counts.get) if pairs else None,  # Earliest breaks ties.
        "whole": next((r.arguments for r in bank if r.views == screen.requested), None),
        "parts_only": combine_parts(screen),
        "one_example": one_example(screen),
    }


def relabel(screen, views, operands):
    """Return an opaque screen and a separate output decoder held by the evaluator."""
    labels = dict(zip(sorted(screen.views), views, strict=True))
    actions = dict(zip(sorted(screen.operands), operands, strict=True))

    def change(pair, mapping):
        return tuple(mapping[k] for k in pair)

    records = tuple(Example(change(r.views, labels), change(r.arguments, actions))
                    for r in screen.successes)
    changed = Screen(tuple(sorted(views)), tuple(sorted(operands)),
                     change(screen.requested, labels), records)
    return changed, {v: k for k, v in actions.items()}


def renamed_predictions(screen):
    """Cross both name permutations. These are computed controls, never model requests."""
    for i, names in enumerate(permutations(("v0", "v1"))):
        for j, tokens in enumerate(permutations(("a0", "a1"))):
            changed, decoder = relabel(screen, names, tokens)
            decoded = {k: tuple(decoder[t] for t in p) if p is not None else None
                       for k, p in predictions(changed).items()}
            yield i, j, decoded


def compatible_products(screen, visible_sides):
    """Identify possible products if only selected bindings from one example are known.

    Independent bijections on the two sides. Excludes semantics, notes and name order.
    """
    if not set(visible_sides) <= {0, 1} or (visible_sides and not screen.successes):
        raise ValueError("Missing or unknown binding")
    maps = [dict(zip(screen.views, p, strict=True)) for p in permutations(screen.operands)]
    result = set()
    for guess in product(maps, repeat=2):
        if all(guess[i][screen.successes[0].views[i]] == screen.successes[0].arguments[i]
               for i in visible_sides):
            result.add(tuple(guess[i][q] for i, q in enumerate(screen.requested)))
    return result
