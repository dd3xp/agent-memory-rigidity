"""Paired estimands for the mirror design, including uninformative case counts."""
from collections import Counter
from itertools import product
from math import comb

from .mirror_correction import ARMS, Mirror, difference, reversal
from .receipt_conflict_control import OUTCOMES


def exact(added, removed):
    """Conditional on non-ties, compare the absolute gap under fair slot swaps."""
    if any(type(v) is not int or v < 0 for v in (added, removed)) or added + removed > 32:
        raise ValueError("Bad discordant counts")
    k, gap = added + removed, abs(added - removed)
    tail = sum(comb(k, j) for j in range(k + 1) if abs(2 * j - k) >= gap)
    return dict(denominator=2**k, tail=tail, two_sided_p=tail / 2**k)


def _summary(pairs):
    differences = [difference(off, stale) for off, stale in pairs]
    added = sum(d["old_shift"] == 1 for d in differences)
    removed = sum(d["old_shift"] == -1 for d in differences)
    return dict(n=len(pairs), added=added, removed=removed, ties=len(pairs) - added - removed,
                **{key: sum(d[key] for d in differences) for key in differences[0]})


def score(eligible, decisions):
    """Use the entire prequalified roster. Each off decision enters the primary only once."""
    roster = set(eligible)
    if (not roster or len(roster) != len(eligible)
            or any(type(p) is not int or p not in range(4) for p in roster)):
        raise ValueError("Require distinct eligible panels")
    scenes = [Mirror(*coords) for coords in product(sorted(roster), range(1, 5), range(2))]
    if (set(decisions) != set(scenes) or any(set(row) != set(ARMS)
            or any(v not in OUTCOMES for v in row.values()) for row in decisions.values())):
        raise ValueError("Incomplete assignment or unresolved product")
    pairs, widths, writers = [], {}, {}
    crossovers = Counter()
    by_writer = {}
    for s in scenes:
        row = decisions[s]
        stable = decisions[Mirror(s.panel, s.width, 1 - s.side)]
        author = s.author("stale")
        if author != Mirror(s.panel, s.width, 1 - s.side).author("current"):
            raise ValueError("Mirror broke the authored comparison")
        pair = row["off"], row["stale"]
        pairs.append(pair)
        widths.setdefault(s.width, []).append(pair)
        writers.setdefault(author, []).append(pair)
        event = reversal(stable["off"], stable["current"], *pair)
        crossovers.update(event)
        by_writer.setdefault(author, Counter()).update(event)
    if crossovers["opportunity"] > len(pairs) // 2:
        raise ValueError("Two directions claimed the same control")
    main = _summary(pairs)
    test = exact(main["added"], main["removed"])
    main.update(shift_rate=main["old_shift"] / len(pairs), **test,
                positive=main["old_shift"] > 0 and test["two_sided_p"] <= .05)
    return dict(primary=main, mirror_pairs=len(pairs) // 2, **crossovers,
                by_width={str(w): _summary(group) for w, group in widths.items()},
                by_stale_writer={str(w): dict(**_summary(group), **by_writer[w])
                                 for w, group in sorted(writers.items())})
