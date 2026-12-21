"""Observe submission before comparing any treatment labels."""
from collections import Counter

from research.build_reuse import canonical
from .checklist37_design import ARMS, CAP, STUDY, check_plan
from .plan_scaffold import sign_tail
from .selective_graph import METHODS
from .split_control import edit_mask
from .split_release import PAIRS


def endpoint(outcome, commands, reference, target):
    """A decoded publish string alone is insufficient. Observe the executed product."""
    path, tag = outcome["path"], outcome["submitted"]
    k = len(path)
    if (outcome["goal"] != edit_mask(PAIRS[reference], PAIRS[target])
            or k > len(commands or []) or any(p["action"] != c.split()[0]
                                               for p, c in zip(path, commands or []))):
        raise ValueError("Unbound outcome")
    actual = None
    if tag is not None:
        if (k < 2 or k != len(commands) or commands[-1] != "publish"
                or path[-1]["status"] not in ("rejected", "published")
                or path[-2]["status"] != "materialized" or path[-2]["action"] not in METHODS):
            raise ValueError("Missing final executed operation")
        args = tuple(commands[-2].split()[1:])
        actual = PAIRS.index(args)
        if edit_mask(PAIRS[reference], args) != tag:
            raise ValueError("Wrong product label")
    if (outcome["delivered"] != (actual == target)
            or bool(k and path[-1]["status"] == "published") != (actual == target)
            or (tag is None and k > 1 and path[-1]["action"] == "publish"
                and path[-2]["status"] == "materialized")):
        raise ValueError("Invalid publication")
    status = ("absent" if actual is None else "delivered" if actual == target else
              "old" if actual == reference else "other")
    return dict(submitted=actual is not None, absolute=actual, delivered=outcome["delivered"],
                product=status, work=outcome["work"])


def contrast(deltas):
    d = list(deltas)
    if len(d) != 32 or any(type(x) is not int or abs(x) > 1 for x in d):
        raise ValueError("All 32 submission comparisons required")
    g, l, n = d.count(1), d.count(-1), len(d)
    p = sign_tail(g, l)
    return dict(net=g-l, rate=(g-l)/n, gains=g, losses=l, ties=n-g-l, n=n, two_sided_p=p,
                assignments=2**n, extreme=int(p*2**n), supports_checklist=bool(g > l and p <= .05))


def summarize(plan, report):
    check_plan(plan)
    if report["study"] != STUDY or len(report["rows"]) != CAP:
        raise ValueError("Incomplete study")
    results = iter(report["rows"])
    scenes = []
    for group in plan["schedule"]:
        for start in range(0, len(group["sequence"]), 4):
            block = group["sequence"][start:start+4]
            cells = {}
            for item in block:
                row = next(results)
                if (row["group"] != group["name"]
                        or canonical(item) != canonical({k: row[k] for k in item})):
                    raise ValueError("Changed assignment, source or order")
                mark = endpoint(row["outcome"], row["commands"], row["reference"], row["target"])
                cells[item["arm"]] = dict(slot=item["slot"], **mark)
            if set(cells) != set(ARMS):
                raise ValueError("Missing position")
            meta = {k: block[0][k] for k in ("scene", "writer", "target", "reference", "changed",
                                           "width", "rotation", "window", "examples")}
            delta = int(cells["F1"]["submitted"]) - int(cells["F0"]["submitted"])
            scenes.append(dict(**meta, block=group["owner"], order=list(cells), arms=cells, delta=delta))
    counts = {a: dict(Counter(s["arms"][a]["product"] for s in scenes)) for a in ARMS}
    return dict(scenes=scenes, counts=counts, registered=contrast(s["delta"] for s in scenes))
