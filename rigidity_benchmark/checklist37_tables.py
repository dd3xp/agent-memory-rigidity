"""Paired contrasts on all prespecified positions, including failed deliveries."""
from collections import Counter, defaultdict
from itertools import product

from .checklist37_design import ARMS


def recount(rows, primary):
    """Read the path directly. Use signed convolution independent of the sign-tail code."""
    cells = defaultdict(dict)
    for row in rows:
        path = row["outcome"]["path"]
        reached = int(len(path) >= 2 and path[-1]["action"] == "publish"
                      and path[-2]["status"] == "materialized" and path[-1]["status"] in ("published", "rejected"))
        if reached != (row["outcome"]["submitted"] is not None) or row["arm"] in cells[row["scene"]]:
            raise ValueError("Submitted product does not match the executed graph")
        cells[row["scene"]][row["arm"]] = reached
    dist = Counter({0: 1})
    deltas = []
    for i in range(32):
        c = cells[i]
        if set(c) != set(ARMS):
            raise ValueError("Missing scene")
        d = c["F1"] - c["F0"]
        deltas.append(d)
        nxt = Counter()
        for k, count in dist.items():
            nxt[k+d] += count
            nxt[k-d] += count
        dist = nxt
    net = sum(deltas)
    n = sum(m for k, m in dist.items() if abs(k) >= abs(net))
    expected = dict(net=net, rate=net/32, gains=deltas.count(1), losses=deltas.count(-1),
                    ties=deltas.count(0), n=32, two_sided_p=n/2**32, assignments=2**32,
                    extreme=n, supports_checklist=bool(net > 0 and n/2**32 <= .05))
    if len(cells) != 32 or expected != primary:
        raise ValueError("Independent submission contrast failed")


PAIRS = (("F0", "F1"), ("O0", "O1"), ("F0", "O0"), ("F1", "O1"))
PRODUCTS = ("absent", "delivered", "old", "other")


def levels(rows):
    groups = {}
    for arm in ARMS:
        values = [r for r in rows if r["arm"] == arm]
        n = len(values)
        categories = Counter(r["product"] for r in values)
        if n != len(rows)//4 or set(categories) - set(PRODUCTS):
            raise ValueError("Unbalanced arms or unrecognized products")
        groups[arm] = dict(
            n=n, submitted=n-categories["absent"], wrong=categories["old"]+categories["other"],
            **{k: categories[k] for k in PRODUCTS},
            correct_old=sum(r["product"] == "delivered" and not r["changed"] for r in values),
            one_wrong=sum(r["wrong_sides"] in ("east", "west") for r in values),
            efficient=sum(r["efficient"] for r in values), work=sum(r["work"] for r in values),
            total_work=sum(r["total"] for r in values), pipe=sum(r["pipe_required"] for r in values),
            endings=dict(Counter(r["stop"] for r in values if not r["submitted"])),
            insert_read=dict(Counter(r["inserted_read"] for r in values if r["inserted_read"])),
            unsubmitted_pair_correct=sum(not r["submitted"] and r["scheduled_correct"] is True for r in values),
            unsubmitted_pair_missing=sum(not r["submitted"] and r["scheduled_correct"] is None for r in values),
        )
    return groups


def effect(pairs, key):
    diffs = [int(b[key])-int(a[key]) for a, b in pairs]
    return dict(n=len(pairs), net=sum(diffs), gains=diffs.count(1), losses=diffs.count(-1), ties=diffs.count(0))


def comparisons(cells):
    out = {}
    for a, b in PAIRS:
        pairs = [(v[a], v[b]) for v in cells]
        gains = [(x, y) for x, y in pairs if not x["delivered"] and y["delivered"]]
        losses = [(x, y) for x, y in pairs if x["delivered"] and not y["delivered"]]
        valid = [(x, y) for x, y in pairs if x["submitted"] and y["submitted"]]
        out[b+"-"+a] = dict(
            delivery=effect(pairs, "delivered"), submission=effect(pairs, "submitted"),
            gain_from=dict(Counter(x["product"] for x, _ in gains)),
            loss_to=dict(Counter(y["product"] for _, y in losses)),
            both_submitted=len(valid), same_site_method=sum(x["route"] == y["route"] for x, y in valid),
            same_prefix=sum(x["prefix"] == y["prefix"] for x, y in valid),
            route_matched_losses=[x["scene"] for x, y in losses if y["submitted"]
                                  and x["prefix"] == y["prefix"] and x["route"] == y["route"]
                                  and x["work"] == y["work"]],
            movements={f"{u}->{v}": sum(x["product"] == u and y["product"] == v for x, y in pairs)
                       for u, v in product(PRODUCTS, repeat=2)},
        )
    return out


def both_goals(writers, level):
    """Conjunctions of observed decisions. The two worlds reuse the same author's old order."""
    f, o = "F"+level, "O"+level
    out = []
    for writer, goals in sorted(writers.items()):
        s, c = goals[False], goals[True]
        sf, so, cf, co = s[f], s[o], c[f], c[o]
        chance = not sf["delivered"] and cf["delivered"]
        switch = chance and so["delivered"] and not co["delivered"]
        repeated = so["delivered"] and co["product"] == "old"
        out.append(dict(writer=writer, width=sf["width"], stable=sf["scene"], changed=cf["scene"],
                        opportunity=chance, help_stable_hurt_changed=switch, aligned=switch and repeated,
                        same_old_product=repeated, stable_gain=not sf["delivered"] and so["delivered"],
                        changed_loss=cf["delivered"] and not co["delivered"],
                        changed_exact_loss=cf["delivered"] and co["product"] == "old",
                        changed_missing_loss=cf["delivered"] and not co["submitted"],
                        changed_without_note_old=cf["product"] == "old"))
    return dict(authors=out, totals={k: sum(r[k] for r in out) for k, v in out[0].items() if type(v) is bool})


def aggregate(items):
    writers, scenes = defaultdict(dict), defaultdict(dict)
    for r in items:
        v = scenes[r["scene"]]
        if r["arm"] in v or writers[r["writer"]].setdefault(r["changed"], v) is not v:
            raise ValueError("Repeated cell or incompatible target assignment")
        v[r["arm"]] = r
    if (set(scenes) != set(range(32)) or set(writers) != set(range(1, 17))
            or any(set(x) != set(ARMS) for x in scenes.values())
            or any(set(x) != {False, True} for x in writers.values())):
        raise ValueError("Incomplete author or scene")

    def one(cells):
        rows = [r for v in cells for r in v.values()]
        cmp = comparisons(cells)
        delta = {k: cmp["O1-O0"][k]["net"] - cmp["F1-F0"][k]["net"] for k in ("submission", "delivery")}
        return dict(arms=levels(rows), changes=cmp, checklist_by_workflow_net=delta)

    def by(key):
        bins = defaultdict(list)
        for scene in scenes.values():
            bins[str(scene["F0"][key])].append(scene)
        return {k: one(v) for k, v in bins.items()}

    return dict(all_scenes=one(scenes.values()), stable=one([w[False] for w in writers.values()]),
                changed=one([w[True] for w in writers.values()]),
                same_author={k: both_goals(writers, k) for k in ("0", "1")},
                **{k: by(k) for k in ("width", "reference", "target", "block", "first_example")})
