"""Qualify fresh physical inputs and exact-test resolution before collecting any decisions."""
from argparse import ArgumentParser
from itertools import chain
from math import comb
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .bound41_design import plan as bound_plan
from .runner import save
from .split_learning import _inputs, _reserve
from .split_release import PAIRS, build
from .symmetric40_design import lessons as earlier_lessons, settings
from .third_view_control import exact, qualify
from .third42_design import STUDY, allowed_slots, check_plan, lessons, plan


def resolution():
    """Minimum majority size to reject the two-sided sharp null for each nonzero total."""
    rows = []
    for n in range(33):
        threshold = None
        for a in range((n+1)//2, n+1):
            count = sum(comb(n, i) for i in range(n+1) if abs(2*i-n) >= 2*a-n)
            test = exact([1]*a + [-1]*(n-a) + [0]*(32-n))
            if (count, 2**n) != (test["extreme"], test["support"]):
                raise ValueError("Inconsistent exact support")
            if count * 20 <= 2**n and threshold is None:
                threshold = a
        rows.append(dict(nonzero=n, minimum_majority=threshold))
    if [r["minimum_majority"] for r in rows[:7]] != [None]*6+[6]:
        raise ValueError("Unexpected conditional resolution")
    return rows


def anchors(root, authors, heldout):
    stamps = set()
    old = chain.from_iterable(h.seeds for h in authors)
    for seed in chain(old, heldout):
        task = build(root/str(seed), seed, seed+37, "distinct", 1, PAIRS[0])
        _reserve(stamps, _inputs(task))
    return stamps


def qualification():
    roster = plan()
    allowed_slots(roster)
    groups = roster["schedule"]
    older = [settings(panel)[0] for panel in range(4)]
    older.extend(g["heldout"] for g in bound_plan()["schedule"])
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        previous = anchors(root/"previous", earlier_lessons(), older)
        current = anchors(root/"current", lessons(), [g["heldout"] for g in groups])
        if (len(previous), len(current), len(previous & current)) != (44, 36, 0):
            raise ValueError("Acquisition or evaluation inputs overlap the previous two studies")
        checked = [qualify(root/g["name"], g["heldout"], g["menu_seed"]) for g in groups]
    checks = [row for item in checked for row in item["checks"]]
    return dict(study=STUDY, plan=check_plan(roster), model_calls=0,
                scope="Anchor files in v40, v41 and v42 only. All ten layouts on each new file set.",
                previous_anchor_files=len(previous), fresh_anchor_files=len(current),
                anchor_overlap=0, fresh_anchor_digest=digest(canonical(sorted(current))),
                layouts=checked, programs=sum(r["published"] + r["rejected"] for r in checks),
                delivered=sum(r["published"] for r in checks), resolution=resolution())


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    save(parser.parse_args().output, qualification())
