"""Reconstruct the terminal state of every fixed-action path before scoring it."""
from collections import defaultdict

from research.build_reuse import canonical
from .diversity_state import sites
from .split_release import PAIRS
from .third_view import BRIDGE, RECIPES, competitors
from .third_view_control import exact, signed_loss
from .third42_design import STUDY, check_plan

GOALS = PAIRS + BRIDGE


def path(group, row):
    """From the selected site, two reads fix the representation and method."""
    choice = row["decision"]
    goal = GOALS[row["target"]]
    if choice is None:
        reason = row["outcome"]["terminal"]
        if reason not in ("invalid", "refusal", "output_limit"):
            raise ValueError("Unclassified absence")
        return dict(terminal=reason, submitted=False, delivered=False, product=None, work=0,
                    commands=[], states=["catalog_inspected"])
    options = sites(group["menu_seed"], row["width"], row["rotation"])
    site, first = choice["workspace"], choice["first"]
    pair = choice["east"], choice["west"]
    if (set(choice) != {"workspace", "first", "east", "west"} or site not in options
            or type(first) is not int or first not in (0, 1) or pair not in RECIPES):
        raise ValueError("Unknown program")
    kind, price, _ = options[site]
    commands = [["read", f"{site}/{first}"], ["read", f"{site}/{1-first}"], [kind, *pair], ["publish"]]
    states = ["catalog_inspected", "read", "read", "materialized", "published" if pair == goal else "rejected"]
    return dict(terminal="execute", submitted=True, delivered=pair == goal, work=2*price+512,
                product=RECIPES.index(pair), commands=commands, states=states)


def classify(target, arm, pair):
    if pair is None:
        return "absent"
    if pair == target:
        return "correct"
    if target in BRIDGE:
        old = competitors(target)
        if pair in old.values():
            if arm == "off":
                return next(k for k, p in old.items() if pair == p)
            return "assigned" if old[arm] == pair else "rival"
    return "other"


def compare(plan, eligible, rows):
    check_plan(plan)
    if eligible not in ([], [1], [2], [1, 2]):
        raise ValueError("Invalid eligibility")
    cells, scores = [], []
    stream = iter(rows)
    for group in plan["schedule"]:
        if group["owner"] not in eligible:
            continue
        blocks = defaultdict(dict)
        for item in group["sequence"]:
            row = next(stream, None)
            if (not row or row["group"] != group["name"]
                    or canonical({k: row[k] for k in item}) != canonical(item)):
                raise ValueError("Omitted or reordered decision")
            state = path(group, row)
            if canonical(state) != canonical(row["outcome"]):
                raise ValueError("Outcome not reached by this path")
            blocks[item["scene"]][row["arm"]] = row
        for scene, arms in blocks.items():
            ref = arms["off"]
            changed, idx = ref["changed"], ref["target"]
            goal = GOALS[idx]
            if set(arms) != ({"off", "uniform", "mixed"} if changed else {"off", "matched"}):
                raise ValueError("Incomplete pairing")
            products = {k: RECIPES[r["outcome"]["product"]] if r["outcome"]["submitted"] else None
                        for k, r in arms.items()}
            labels = {k: classify(goal, k, p) for k, p in products.items()}
            point = signed_loss(goal, **products) if changed else None
            if changed:
                scores.append(point)
            cells.append(dict(scene=scene, group=ref["group"], target=idx, width=ref["width"],
                              changed=changed, labels=labels, point=point))
    sentinel = object()
    if (next(stream, sentinel) is not sentinel or len(cells) != 32*len(eligible)
            or len(scores) != 16*len(eligible)):
        raise ValueError("Incorrect number of scenes")
    primary = exact(scores) if scores else None
    if primary:
        primary.update(rate=sum(scores)/len(scores), positive=scores.count(1), negative=scores.count(-1),
                       zero=scores.count(0), risk=sum(c["changed"] and c["labels"]["off"] == "correct" for c in cells))
    return dict(eligible=eligible, cells=cells, registered=primary)


def summarize(plan, report):
    if report["study"] != STUDY:
        raise ValueError("Unexpected study")
    enrollment = report["enrollment"]
    people = enrollment["rows"]
    if (len(people) != 8 or [p["owner"] for p in people] != list(range(1, 9))
            or any(p["staged"] != bool(p["note"] and p["deliveries"]) for p in people)):
        raise ValueError("Wrong author roster")
    admitted = [g["owner"] for g in plan["schedule"] if all(people[i-1]["staged"] for i in g["sources"])]
    if admitted != enrollment["blocks"] or len(admitted) != enrollment["counts"]["eligible"]:
        raise ValueError("Eligibility mismatch")
    return compare(plan, admitted, report["rows"])
