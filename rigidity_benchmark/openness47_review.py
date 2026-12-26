"""Descriptive follow-up after observing the registered endpoint. No further tests."""
from collections import Counter
from itertools import combinations

from .openness47_aggregate import aggregate
from .openness47_design import WIDTHS
from .openness47_score import summarize


def _direction(numbers):
    return dict(higher=sum(x > 0 for x in numbers), same=numbers.count(0),
                lower=sum(x < 0 for x in numbers))


def _paired_prices(pairs):
    joint = [p for p in pairs if p["joint"]]
    totals = {arm: sum(p["outcomes"][arm]["price"] for p in joint)
              for arm in ("procedure", "facts")}
    difference = totals["procedure"]-totals["facts"]
    if difference != sum(p["cost"] for p in joint):
        raise ValueError("Unmatched charges")
    return dict(assigned=len(pairs), joint=len(joint), paid=totals,
                difference=difference, mean=difference/len(joint) if joint else None,
                direction=_direction([p["cost"] for p in joint]))


def _recurrence(writers, arm):
    frequencies = Counter(sum(block[w]["outcomes"][arm]["old"] for w in block)
                          for block in writers)
    overlap = []
    for low, high in combinations(WIDTHS[1:], 2):
        both = lower = upper = neither = 0
        for block in writers:
            x, y = (block[w]["outcomes"][arm]["old"] for w in (low, high))
            both += x and y
            lower += x and not y
            upper += y and not x
            neither += not x and not y
        overlap.append(dict(low=low, high=high, both=both, low_only=lower,
                            high_only=upper, neither=neither))
    return dict(reuse_0_1_2_3=[frequencies[k] for k in range(4)], overlap=overlap)


def review(plan, report):
    counts = aggregate(plan, report)
    score = summarize(plan, report)
    assigned = report["rows"]
    writers = {}
    for i, pair in enumerate(score["comparisons"]):
        left, right = assigned[2*i:2*i+2]
        if left["owner"] != right["owner"] or left["scene"] != right["scene"]:
            raise ValueError("Mixed histories")
        if pair["changed"] and pair["width"] > 1:
            block = writers.setdefault(left["owner"], {})
            if pair["width"] in block:
                raise ValueError("Repeated writer")
            block[pair["width"]] = pair
    blocks = list(writers.values())
    if len(blocks) != counts["enrollment"]["admitted"] or any(
            set(block) != set(WIDTHS[1:]) for block in blocks):
        raise ValueError("Incomplete histories")
    pairs = [p for b in blocks for p in b.values()]
    joint = _paired_prices(pairs)
    cells = [c for c in counts["cells"] if c["changed"] and c["width"] > 1]
    if (joint["joint"] != sum(c["delivery"]["both"] for c in cells)
            or joint["difference"] != sum(c["joint_spending"]["difference"] for c in cells)):
        raise ValueError("Cell totals disagree")
    return dict(post_hoc=True, changed_multiple_only=True, histories=len(blocks),
                recurrence={arm: _recurrence(blocks, arm) for arm in ("procedure", "facts")},
                net_old_count_by_writer=_direction([sum(p["delta"] for p in b.values()) for b in blocks]),
                spending=joint)
