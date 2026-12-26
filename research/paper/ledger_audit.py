"""Custodial cross-check. Pass already authenticated records in memory, never publish them.

The fixed studies have a submitted seven-line plan for every observed decision.
An unobserved slot is allowed only for the capped study. Unexpected non-submissions
must be reviewed separately, not scored as zero-cost answers.
"""

from collections import Counter, defaultdict

from .ledger_checks import consistent, count, totals
from .ledger_edits import Sheet, ladder, new_sheet, require, savings


def training(block, swapped):
    """Derive historical endpoints without reading any notes or trusting anchor labels."""
    variants = {"a": range(7)}
    if "perm" in block:
        variants["b"] = block["perm"]
    rates = tuple(-r if swapped else r for r in block["offsets"])
    result = {}
    for arm, indices in variants.items():
        require(sorted(indices) == list(range(7)), "Bad training assignment")
        offers = []
        for old in block["old"]:
            a, v = (tuple(old[k][j] for j in indices) for k in ("amounts", "volumes"))
            offers.append(Sheet(a, v, rates, 4).menu())
        require(len(offers) == 2 and len(offers[0]) == 1 and offers[0] == offers[1],
                "Training did not have one common solution")
        plan, price = next(iter(offers[0].items()))
        require(price == (34 if swapped ^ (arm == "b") else 22), "Prior price mismatch")
        result[arm] = plan
    return result


def canonical_plan(plan, mirror):
    return plan.translate(str.maketrans("01", "10")) if mirror else plan


def submit(block, group, item, swapped, record):
    """Check the displayed sums and individual fees before undoing the display mapping."""
    args = dict(flipped=item["changed"] ^ swapped, axis=item["ledger"])
    menu = new_sheet(block, item["width"], **args).menu()
    mirror = group["mirrored"]
    shown = new_sheet(block, item["width"], mirrored=mirror, **args)
    require({canonical_plan(p, mirror): c for p, c in shown.menu().items()} == menu,
            "Mirroring changed the offer")
    if record is None:
        return menu, None
    require({k: v for k, v in record.items() if k != "outcome"} == dict(item, owner=group["owner"]),
            "Wrong scheduled action")
    selected = shown.verify(record["outcome"], group["names"])
    return menu, canonical_plan(selected, mirror)


def scene_choices(study, block, group, records, charges):
    scenes = {}
    swap = group.get("cheap_before", "a") == "b"
    old = training(block, swap)
    require(set(old) == ({"a", "b"} if study == 46 else {"a"}), "Missing prior endpoint")
    for item in group["sequence"]:
        axis, w, changed, arm = (item[k] for k in ("ledger", "width", "changed", "arm"))
        multiple = axis == "growing" and w > 1
        key = (axis, w, changed)
        record = records.pop(item["slot"], None)
        menu, choice = submit(block, group, item, swap, record)
        require(len(menu) == (w if multiple else 1), "Wrong menu size")
        group_choices = scenes.setdefault(key, {})
        require(arm not in group_choices, "Repeated arm")
        group_choices[arm] = choice
        name = arm
        if study == 46 and arm != "off":
            name = "from34" if swap ^ (arm == "b") else "from22"
        line = charges["multiple" if multiple else "single", "changed" if changed else "stable", name]
        line["planned"] += 1
        if record is None:
            require(study == 45, "Unexpected missing submission")
            continue
        cost = record["outcome"]["cost"]
        valid = choice in menu
        line.update(n=1, submitted=1, delivered=int(valid),
                    charged=cost, rejected_charge=0 if valid else cost)
    return scenes, old, swap


def contrast(study, old, menu, actions, tally):
    """Use exactly one pair per scene. The no-history arm is shared in the exchange."""
    costly = max(menu, key=menu.get)
    if study == 46:
        require(set(actions) == {"a", "b", "off"} and set(old.values()) == {
            p for p, c in menu.items() if c in (22, 34)}, "Wrong history contrast")
        left = next(k for k in old if old[k] == costly)
        right = "a" if left == "b" else "b"
    else:
        require(set(actions) == {"note", "off"} and old["a"] == costly, "Wrong prior")
        left, right = "note", "off"
    x, y = actions[left], actions[right]
    if None in (x, y):
        require(study == 45 and x is y is None, "Unpaired focal outcome")
        tally["missing"] += 1
        return None
    require(x in menu and menu.get(y) == menu.get(actions["off"]) == 22,
            "Focal results require a delivered choice and optimal comparisons")
    tally.update(pairs=1, positive=int(x == costly and y != costly),
                 negative=int(x != costly and y == costly), gap=menu[x] - menu[y],
                 old_gap=12 * ((x == costly) - (y == costly)))
    curve = savings(menu, x)
    direct = tuple(menu[x] - min(fee for a, fee in menu.items()
                                if (int(a, 2) ^ int(x, 2)).bit_count() <= k) for k in range(8))
    require(curve == direct, "Independent edit calculation disagrees")
    return curve


def review(study, blocks, schedule, actions, panel_inputs):
    """Return internal aggregates. Even exact edit sums can expose choices in small panels."""
    records = dict(actions)
    require(len(records) == {44: 192, 45: 175, 46: 144}[study], "Wrong received count")
    charges, tests, sample = defaultdict(Counter), defaultdict(Counter), defaultdict(list)
    for group in schedule:
        block = blocks[group["owner"] - 1]
        scenes, old, swap = scene_choices(study, block, group, records, charges)
        require(len(scenes) == (8 if study == 46 else 16), "Missing scene")
        for changed in ((True, False) if study == 46 else (True,)):
            label = f"v{study}_" + ("up" if changed else "same")
            menus = ladder(block, swap ^ changed)
            sample[label].append(tuple(contrast(study, old, menu, scenes["growing", w, changed],
                                                tests[label]) for w, menu in enumerate(menus, 2)))
    require(not records, "Unmatched submissions")
    vectors = {}
    for label, rows in sample.items():
        panel = panel_inputs[label]
        require(consistent(rows, panel) and [list(totals(c)) for c in zip(*rows, strict=True)]
                == panel["available"], "Actual links do not match public summaries")
        vectors[label] = count(rows)
    return charges, tests, vectors
