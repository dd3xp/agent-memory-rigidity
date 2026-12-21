"""Separate changes in delivery credit from changes in the submitted product.

Report integer half-units to preserve the accounting identity under subtraction.
Products are recorded choices. Missing transport outcomes cannot be scored.
"""
from argparse import ArgumentParser
from pathlib import Path

from .rollup_geometry import PLANS
from .runner import load, save


ABSENT = "not_submitted"
FIELDS = ("narrow", "wide", "net", "credit_twice", "choice_twice")


def bridge(narrow, wide, early, late):
    """Evaluate each observed product under both acceptance sets."""
    if not narrow or not set(narrow) <= set(wide) <= set(PLANS):
        raise ValueError("Expected nonempty nested sets of accepted products")
    for value in (early, late):
        if value != ABSENT and value not in PLANS:
            raise ValueError("Unknown outcome, expected a known product or explicit non-submission")

    a, b = int(early in narrow), int(early in wide)
    c, d = int(late in narrow), int(late in wide)
    return dict(early=early, late=late, product_changed=early != late,
                narrow=a, wide=d, net=d-a, early_under_wide=b, late_under_narrow=c,
                credit_twice=(b-a)+(d-c), choice_twice=(c-a)+(d-b))


def contrast(left, right):
    return {key: left[key]-right[key] for key in FIELDS}


def compare(cells, goal, low, high, outcomes):
    """One history, amount goal and pair of tolerances. Keep both ledgers."""
    if type(low) is not int or type(high) is not int or not 1 <= low < high <= 4:
        raise ValueError("Two ordered tolerances are required")
    if len({row["previous"] for row in cells if row["amount"] == goal}) != 1:
        raise ValueError("Expected one oriented previous product")
    reports = {}
    for ledger in ("growing", "flat"):
        accepted = []
        for tick in (low, high):
            rows = [c["solutions"] for c in cells if c["ledger"] == ledger and
                    c["amount"] == goal and c["tolerance"] == tick]
            if len(rows) != 1 or len(set(rows[0])) != (tick if ledger == "growing" else 1):
                raise ValueError("Omitted, repeated or mismatched cell")
            accepted.append(rows[0])
        arms = {arm: bridge(*accepted, *outcomes[ledger][arm]) for arm in ("note", "off")}
        reports[ledger] = dict(**arms, note_minus_off=contrast(arms["note"], arms["off"]))
    reports["growing_minus_flat"] = contrast(reports["growing"]["note_minus_off"],
                                             reports["flat"]["note_minus_off"])
    return reports


def demonstration(data):
    """Two artificial policies with fixed outputs at all widths."""
    examples = []
    for block, old, other in ((1, "1111000", "0000101"), (4, "1110000", "0100001")):
        outcomes = {name: dict(note=(old, old), off=(other, other)) for name in ("growing", "flat")}
        row = next(b for b in data["blocks"] if b["number"] == block)
        comparisons = [compare(row["cells"], 22, 1, width, outcomes) for width in (2, 3, 4)]
        examples.append(dict(block=block, comparisons=comparisons))
    total = [{k: sum(e["comparisons"][j]["growing_minus_flat"][k] for e in examples)
              for k in FIELDS} for j in range(3)]
    return dict(type="artificial_fixed_choices", model_calls=0, amount=22, low=1, high=[2, 3, 4],
                examples=examples, sum_growing_minus_flat=total)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("control", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, demonstration(load(args.control)))
