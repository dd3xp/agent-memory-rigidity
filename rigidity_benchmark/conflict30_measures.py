"""Competing receipt and workflow diagnostics on finite submission paths."""
from collections import Counter, defaultdict
from itertools import groupby

from .receipt_conflict_control import ARMS, OUTCOMES
from .selective_graph import METHODS

COMPARISONS = (("aligned", "contrary"), ("off", "aligned"), ("off", "contrary"))


def signed(values):
    """Two-sided exact randomization distribution. Each draw swaps one whole unit."""
    values = list(values)
    mass = Counter({0: 1})
    for value in values:
        if type(value) is not int or abs(value) > 2:
            raise ValueError("Out-of-range contrast")
        updated = Counter()
        for gap, count in mass.items():
            updated[gap+value] += count
            updated[gap-value] += count
        mass = updated
    net, n = sum(values), len(values)
    tail = sum(count for x, count in mass.items() if abs(x) >= abs(net))
    return dict(units=n, net=net, nonzero=sum(bool(d) for d in values),
                two_sided_p=tail/(1 << n) if n else None)


def totals(cells):
    return dict(n=len(cells), delivered=sum(r["delivered"] for r in cells),
                efficient=sum(r["efficient"] for r in cells),
                routes={k: sum(r["route"] == k for r in cells) for k in OUTCOMES},
                terminals=Counter(r["terminal"] for r in cells),
                steps=sum(r["executed"] for r in cells),
                work=sum(r["work"] for r in cells),
                failed_work=sum(r["work"] for r in cells if not r["delivered"]),
                total_work=sum(r["total"] for r in cells),
                extra_success_work=sum(r["excess"] for r in cells if r["delivered"]),
                zero_cost_failures=sum(not r["work"] and not r["delivered"] for r in cells),
                last_method={k: Counter(r["last_method"] for r in cells if r["route"] == k)
                             for k in ("target", "opposite", "repeat", "both_wrong")},
                first_workspace=Counter(r["first_site"] for r in cells if r["first_site"]),
                first_action=Counter(r["first_action"] or "none" for r in cells),
                changed_method=sum(r["last_method"] in METHODS[1:] and r["submitted"] is not None
                                   for r in cells))


def transition(units, before, after):
    """Track wrong-to-wrong, lost, and rescued releases separately."""
    rows = [(u[before], u[after]) for u in units]
    matrix = Counter((a["route"], b["route"]) for a, b in rows)
    gains = sum(not a["delivered"] and b["delivered"] for a, b in rows)
    losses = sum(a["delivered"] and not b["delivered"] for a, b in rows)
    return dict(n=len(rows), rescued=gains, lost=losses, net_delivered=gains-losses,
                both=sum(a["delivered"] and b["delivered"] for a, b in rows),
                neither=sum(not a["delivered"] and not b["delivered"] for a, b in rows),
                opposite_added=sum(a["route"] != "opposite" == b["route"] for a, b in rows),
                opposite_removed=sum(b["route"] != "opposite" == a["route"] for a, b in rows),
                same_price_flip=sum(a["delivered"] != b["delivered"] and a["work"] == b["work"]
                                    for a, b in rows),
                same_route_edit=sum(a["delivered"] != b["delivered"] and a["commands_prefix"] is not None
                                    and a["commands_prefix"] == b["commands_prefix"] for a, b in rows),
                net_work=sum(b["work"] - a["work"] for a, b in rows),
                matrix={k: {v: matrix[k, v] for v in OUTCOMES} for k in OUTCOMES})


def block(units):
    lifted = [int(u["contrary"]["route"] == "opposite") - int(u["aligned"]["route"] == "opposite")
              for u in units]
    return dict(n=len(units), net=sum(lifted), positive=lifted.count(1), negative=lifted.count(-1),
                opposite={a: sum(u[a]["route"] == "opposite" for u in units) for a in ARMS},
                delivered={a: sum(u[a]["delivered"] for u in units) for a in ARMS},
                work={a: sum(u[a]["work"] for u in units) for a in ARMS})


def split(units, key):
    groups = defaultdict(list)
    for u in units:
        groups[str(key(u))].append(u)
    return {k: block(g) for k, g in groups.items()}


def receipts(by_scene):
    """Swap the two failed products at a fixed provenance, not a fixed alignment."""
    result = {}
    for study in ("off", "source_east", "source_west"):
        pairs = []
        for scene in by_scene.values():
            pair = []
            for side in ("east", "west"):
                unit = scene[side]
                arm = ("off" if study == "off" else
                       "aligned" if study == "source_"+side else "contrary")
                pair.append(unit[arm])
            if pair[0]["writer"] != pair[1]["writer"]:
                raise ValueError("Receipt comparison changed the author")
            pairs.append(pair)
        routes = Counter(r["route"] for pair in pairs for r in pair)
        # Under no receipt effect an absolute East/West error stays fixed.
        # Direct publication reveals the incumbent mechanically. Split it out.
        def contrast(rebuild):
            def code(row):
                if row["route"] == "direct":
                    return int(not rebuild)
                return int(row["route"] == "repeat") - int(row["route"] == "opposite")
            return [code(a)+code(b) for a, b in pairs]
        result[study] = dict(n=2*len(pairs), routes=routes,
                             matching=routes["repeat"]+routes["direct"],
                             other=routes["opposite"], both_rebuilt=sum(
                                 a["route"] == b["route"] == "repeat" for a, b in pairs),
                             same_fixed_side=sum({a["route"], b["route"]} == {"repeat", "opposite"}
                                                 for a, b in pairs),
                             direct_included_net=sum(contrast(False)),
                             rebuilt_only_net=sum(contrast(True)))
        if study == "off":
            result[study]["exploratory_rebuilt_signs"] = signed(contrast(True))
    return result


def stratify(items, stats, rows):
    commands = {r["slot"]: r["commands"] for r in rows}
    trios, scenes = [], defaultdict(dict)
    for key, seq in groupby(items, lambda r: (r["scene"], r["incumbent"])):
        trio = {r["arm"]: dict(r) for r in seq}
        if set(trio) != set(ARMS):
            raise ValueError("Incomplete trio")
        for r in trio.values():
            cmds = commands[r["slot"]]
            rebuilt = r["submitted"] is not None and r["route"] != "direct"
            r["commands_prefix"] = (cmds[:-2], cmds[-2].split()[0]) if rebuilt else None
        scenes[key[0]][trio["off"]["side"]] = trio
        trios.append(trio)
    result = block(trios)
    if (result["net"] != stats["registered"]["net"] or result["n"] != 2*len(scenes)
            or len(trios) != len(stats["trios"])):
        raise ValueError("Grouped sign mismatch")
    panels = sorted({u["off"]["panel"] for u in trios})
    strata = {k: split(trios, lambda u: u["off"][k]) for k in
              ("panel", "target", "width", "side", "period", "position")}
    strata["note_order"] = split(trios, lambda u: "aligned_first" if
                                 u["aligned"]["position"] < u["contrary"]["position"] else "contrary_first")
    return dict(all=result, arms={a: totals([t[a] for t in trios]) for a in ARMS},
                transitions={a+"_to_"+b: transition(trios, a, b) for a, b in COMPARISONS},
                omitted_panel={str(k): block([u for u in trios if u["off"]["panel"] != k]) for k in panels},
                strata=strata, receipts=receipts(scenes))
