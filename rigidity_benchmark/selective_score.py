"""Deterministic v19 action classification and matched-set inference."""
from collections import Counter
from math import comb

from .selective_design import OWNERS, STUDY, check_plan


def classify(row):
    obs = row["outcome"]
    path = obs["path"]
    done = [e["edit"] for e in path if e["status"] == "materialized"]
    delivered = obs["delivered"]
    if (type(delivered) is not bool or type(obs["efficient"]) is not bool
            or obs["goal"] != row["goal"] or (obs["terminal"] == "unavailable")
            or obs["work"] != sum(e["cost"] for e in path)
            or delivered != bool(path and path[-1]["status"] == "published")
            or obs["efficient"] != (delivered and obs["work"] == obs["minimum"])):
        raise ValueError("Unconfirmed or inconsistent trial")
    first = done[0] if done else None
    goal = obs["goal"]
    return dict(first=first, delivered=delivered, efficient=obs["efficient"],
                first_and_delivered=delivered and first == goal,
                untouched=delivered and not done, work=obs["work"],
                old_route_loss=obs["dominated_old"])


def exact(differences):
    """One independent fair coin per (eligible history, menu, price), shared across changes."""
    counts = Counter(differences)
    if set(counts) - {-1, 0, 1}:
        raise ValueError("Expected a binary endpoint for each arm")
    m = counts[1] + counts[-1]
    net = counts[1] - counts[-1]
    extreme = sum(comb(m, k) for k in range(m+1) if abs(2*k-m) >= abs(net))
    p = extreme / (1 << m) if differences else None
    return dict(n=len(differences), net_facts_minus_note=net, gains=counts[1], losses=counts[-1],
                ties=counts[0], two_sided_p=p, supports_harm=bool(net > 0 and p <= .05))


def summarize(plan, report):
    check_plan(plan)
    enrollment = report["enrollment"]
    sources = enrollment["rows"]
    eligible = {h["owner"] for h in sources if h["staged"]}
    if (report["study"] != STUDY or len(sources) != OWNERS
            or [h["owner"] for h in sources] != list(range(1, OWNERS+1))
            or len(eligible) != enrollment["counts"]["eligible"]
            or any(h["staged"] != bool(h["deliveries"] and h["note"]) for h in sources)):
        raise ValueError("Unreconciled acquisition")
    expected = [(g, i) for g in plan["schedule"] if g["owner"] in eligible for i in g["sequence"]]
    pairs = {}
    for (g, i), r in zip(expected, report["rows"], strict=True):
        if any(r[k] != i[k] for k in ("slot", "goal", "arm")) or r["group"] != g["name"]:
            raise ValueError("Changed or reassigned decision")
        pairs.setdefault(g["name"], {}).setdefault(i["goal"], {})[r["arm"]] = classify(r)
    deltas, joint = [], []
    for g in plan["schedule"]:
        if g["owner"] not in eligible or g["panel"] == "copies":
            continue
        results = pairs[g["name"]]
        success = {a: int(all(results[side][a]["first_and_delivered"] for side in ("east", "west")))
                   for a in ("facts", "note")}
        deltas.append(success["facts"] - success["note"])
        joint.append(dict(group=g["name"], owner=g["owner"], width=g["width"], price=g["price"], **success))
    if len(deltas) != len(eligible)*7:
        raise ValueError("Incomplete set")
    return dict(registered=exact(deltas), joint=joint, pairs=pairs, enrolled=OWNERS, eligible=len(eligible))
