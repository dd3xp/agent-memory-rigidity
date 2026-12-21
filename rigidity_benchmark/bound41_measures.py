"""Accounting for a shared reference and for repeated appearances of a saved procedure."""
from collections import Counter, defaultdict
from itertools import product
from math import comb

from .bound41_design import ARMS
from .bound_release import score

CHANGED = ("A", "B")


def recount(scenes, registered):
    """Independent product count and binomial convolution with one and two unit swaps."""
    n1 = n2 = net = 0
    for s in scenes:
        goals = s["target"]
        off, a, b = [s["arms"][k]["absolute"] for k in ("off", "A", "B")]
        dx = 0
        if off == goals:
            for selected, bit in ((a, 1), (b, 2)):
                if selected is not None:
                    dx += int(selected ^ goals == bit) - int(selected ^ goals == 3-bit)
        if s["delta"] != dx:
            raise ValueError("Incorrect scene sign")
        n1 += abs(dx) == 1
        n2 += abs(dx) == 2
        net += dx
    n = len(scenes)
    mass = sum(comb(n1, i)*comb(n2, j) for i in range(n1+1) for j in range(n2+1)
               if abs((2*i-n1)+2*(2*j-n2)) >= abs(net))
    p = mass/2**(n1+n2)
    if (n != 32 or len({s["scene"] for s in scenes}) != n or registered["net"] != net
            or registered["extreme"] != mass*2**(n-n1-n2) or registered["two_sided_p"] != p):
        raise ValueError("Conditional assignment count differs")
    return dict(nonzero=n1+n2, singles=n1, doubles=n2, net=net, extreme=mass,
                support_size=2**(n1+n2), two_sided_p=p)


def _pairs(rows, selected):
    out = Counter()
    for s in rows:
        base = s["arms"]["off"]
        for key in selected:
            alt = s["arms"][key]
            out["pairs"] += 1
            if base["delivered"]:
                out["at_risk"] += 1
                out["losses"] += not alt["delivered"]
                out["lost_absent"] += not alt["submitted"]
                if key in CHANGED:
                    err = alt["absolute"]
                    out["own"] += err == (s["target"] ^ (1 if key == "A" else 2))
                    out["rival"] += err == (s["target"] ^ (2 if key == "A" else 1))
                    out["both_wrong"] += err == (s["target"] ^ 3)
            elif alt["delivered"]:
                out["rescues"] += 1
                out["rescued_absent"] += not base["submitted"]
            if base["submitted"] and alt["submitted"]:
                out["comparable_routes"] += 1
                out["same_method"] += base["route"][2] == alt["route"][2]
                out["same_workspace"] += base["route"][0] == alt["route"][0]
                out["same_read_order"] += base["route"][1] == alt["route"][1]
                out["identical_route"] += base["route"] == alt["route"]
                if base["delivered"] and not alt["delivered"]:
                    out["lost_with_route_unchanged"] += base["route"] == alt["route"]
    fields = ("pairs at_risk losses rescues rescued_absent lost_absent comparable_routes same_method "
              "same_workspace same_read_order identical_route lost_with_route_unchanged").split()
    if set(selected) <= set(CHANGED):
        fields.extend(("own", "rival", "both_wrong"))
        if out["losses"] != sum(out[k] for k in ("own", "rival", "both_wrong", "lost_absent")):
            raise ValueError("Unclassified loss")
    return {k: out[k] for k in fields} | {"balance": out["rescues"] - out["losses"]}


def describe(rows):
    arms = {}
    for key in ARMS:
        items = [s["arms"][key] for s in rows]
        arms[key] = dict(n=len(items), correct=sum(a["delivered"] for a in items),
                         submitted=sum(a["submitted"] for a in items), additional_work=sum(a["work"] for a in items),
                         products=dict(Counter(a["product"] for a in items)),
                         methods=dict(Counter(a["route"][2] for a in items if a["submitted"])))
    changed = _pairs(rows, CHANGED)
    d = [s["delta"] for s in rows]
    if changed["own"]-changed["rival"] != sum(d):
        raise ValueError("Inconsistent directed losses")
    return dict(n=len(rows), net=sum(d), histogram={str(k): d.count(k) for k in range(-2, 3)},
                arms=arms, stable=_pairs(rows, ("matched",)), changed=changed,
                west=_pairs(rows, ("A",)), east=_pairs(rows, ("B",)),
                joint_changed_deliveries=dict(Counter(
                    str(int(s["arms"]["off"]["delivered"]))+"-"+str(sum(s["arms"][a]["delivered"] for a in CHANGED))
                    for s in rows)))


def missing_bounds(scenes):
    """All possible products for non-submissions. Never impute the registered endpoint."""
    lo = hi = complete = n = 0
    for s in scenes:
        products = [s["arms"][k]["absolute"] for k in ("off", "A", "B")]
        if None not in products:
            n += 1
            complete += s["delta"]
        options = [range(4) if x is None else [x] for x in products]
        scores = [score(s["target"], *x) for x in product(*options)]
        lo += min(scores)
        hi += max(scores)
    return dict(low=lo, high=hi, fully_submitted_triplets=n, complete_net=complete)


def writers(scenes):
    index = defaultdict(dict)
    for s in scenes:
        for arm in ("matched", "A", "B"):
            a = s["arms"][arm]
            index[a["writer"], s["width"]][arm] = s
    if len(index) != 32 or any(set(x) != {"matched", "A", "B"} for x in index.values()):
        raise ValueError("Need one matched and two stale appearances per writer and width")
    links = []
    for (writer, width), cells in sorted(index.items()):
        same = cells["matched"]
        goal = same["target"]
        base = same["arms"]["off"]
        matched = same["arms"]["matched"]
        rescued = not base["delivered"] and matched["delivered"]
        old_losses = []
        for arm in CHANGED:
            s = cells[arm]
            ref, alt = s["arms"]["off"], s["arms"][arm]
            if (s["target"] ^ goal) != (1 if arm == "A" else 2) or s["block"] != same["block"]:
                raise ValueError("Mismatched author")
            if ref["delivered"] and alt["absolute"] == goal:
                old_losses.append(dict(arm=arm, scene=s["scene"], site_fixed=ref["route"][0] == alt["route"][0],
                                       method_fixed=ref["route"][2] == alt["route"][2],
                                       route_fixed=ref["route"] == alt["route"]))
        links.append(dict(writer=writer, width=width, stable_scene=same["scene"], target=goal,
                          stable_off=base["product"], stable_rescue=rescued, old_losses=old_losses,
                          sign_change=bool(rescued and old_losses),
                          identical_routes=bool(rescued and base["route"] == matched["route"]
                                                and any(r["route_fixed"] for r in old_losses))))
    return links


def aggregate(stats):
    scenes = stats["scenes"]
    independent = recount(scenes, stats["registered"])
    links = writers(scenes)
    parts = {}
    for label, attr in (("width", "width"), ("target", "target"), ("panel", "block")):
        parts[label] = {str(k): describe([s for s in scenes if s[attr] == k])
                        for k in sorted(set(s[attr] for s in scenes))}
    parts["composition"] = {k: describe([s for s in scenes if s["target"] in values])
                            for k, values in (("mixed", (1, 2)), ("same", (0, 3)))}
    parts["drop_writer"] = {}
    for i in range(1, 9):
        kept = [s for s in scenes if all(a["writer"] != i for a in s["arms"].values())]
        parts["drop_writer"][str(i)] = dict(n=len(kept), net=sum(s["delta"] for s in kept))
    flips = [k for k in links if k["sign_change"]]
    return dict(recount=independent, all=describe(scenes), missing=missing_bounds(scenes), strata=parts,
                authors=links, reversals=dict(windows=len(flips), writers=sorted({k["writer"] for k in flips}),
                stable_absent=sum(k["stable_off"] == "absent" for k in flips),
                route_fixed=sum(k["identical_routes"] for k in flips)))
