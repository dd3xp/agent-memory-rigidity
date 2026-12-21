"""Matched loss, concentration, missingness, and execution diagnostics."""
from collections import Counter, defaultdict
from itertools import product
from math import comb

from .split_release import ORDERS, PAIRS
from .third_view import ALL, RECIPES
from .third42_score import GOALS


def label(pair):
    return "".join(str((*ORDERS, ALL).index(o)) for o in pair)


def detail(rows, stats, ledger):
    cells = {c["scene"]: c for c in stats["cells"]}
    output = {r["slot"]: r["physical_attempts"][-1]["usage"]["output_tokens"] for r in ledger}
    details = []
    for r in rows:
        state = r["outcome"]
        choice = r["decision"]
        recipe = None if choice is None else RECIPES[state["product"]]
        info = {k: r[k] for k in ("slot", "scene", "group", "window", "position", "width", "arm", "writer")}
        entry = dict(**info, goal=label(GOALS[r["target"]]), terminal=state["terminal"],
                     old=None if not r["writer"] else label(PAIRS[r["source_order"]]),
                     product=None if recipe is None else label(recipe), label=cells[r["scene"]]["labels"][r["arm"]],
                     catalog=768, work=state["work"], output=output[r["slot"]])
        entry.update(workspace=choice["workspace"] if choice else None, first=choice["first"] if choice else None,
                     method=state["commands"][2][0] if choice else None)
        details.append(entry)
    return details


def success(d):
    return int(d["product"] == d["goal"])


def effect(b):
    return success(b["off"])*(success(b["mixed"])-success(b["uniform"]))


def recount(blocks, primary):
    """Separate product-code calculation, with full sign support including tied scenes."""
    if not blocks:
        if primary is not None:
            raise ValueError("No admitted groups")
        return
    values = [effect(b) for b in blocks]
    pos, neg = values.count(1), values.count(-1)
    zeros = values.count(0)
    n = pos+neg
    tail = sum(comb(n, k) for k in range(n+1) if min(k, n-k) <= min(pos, neg))
    if (primary["positive"] != pos or primary["negative"] != neg or primary["zero"] != zeros
            or primary["net"] != pos-neg or primary["scenes"] != len(blocks)
            or primary["two_sided_p"] != (tail << zeros)/2**len(blocks)
            or primary["risk"] != sum(success(b["off"]) for b in blocks)):
        raise ValueError("Independent loss or conditional swap calculation differs")


def sensitivity(blocks):
    """For a missing submission consider both delivery states and never invent a recipe."""
    lower = upper = 0
    complete = []
    for b in blocks:
        domains = [[0, 1] if b[arm]["product"] is None else [success(b[arm])]
                   for arm in ("off", "uniform", "mixed")]
        attainable = [o*(m-u) for o, u, m in product(*domains)]
        lower += min(attainable)
        upper += max(attainable)
        if len(attainable) == 1:
            complete.append(attainable[0])
    return dict(complete=len(complete), complete_net=sum(complete), lower=lower, upper=upper)


def arm_table(pairs):
    note = [a for _, a in pairs]
    both = [(o, a) for o, a in pairs if o["product"] is not None and a["product"] is not None]
    def same(o, a, fields):
        return all(o[k] == a[k] for k in fields)
    fields = ("workspace", "first", "method")
    def route(items):
        return dict(both_submitted=len(items), all_same=sum(same(o, a, fields) for o, a in items),
                    **{k: sum(same(o, a, (k,)) for o, a in items) for k in fields})
    observable = [(o["output"], a["output"]) for o, a in pairs
                  if o["output"] is not None and a["output"] is not None]
    return dict(n=len(pairs), off=sum(success(o) for o, _ in pairs), delivered=sum(map(success, note)),
                losses=sum(success(o) > success(a) for o, a in pairs),
                rescues=sum(success(o) < success(a) for o, a in pairs),
                products=dict(Counter(a["label"] for a in note)),
                lost_products=dict(Counter(a["label"] for o, a in pairs if success(o) > success(a))),
                routes=route(both), loss_routes=route([(o, a) for o, a in both if success(o) and not success(a)]),
                paired_output=dict(pairs=len(observable), off=sum(x for x, _ in observable),
                                   note=sum(y for _, y in observable), fewer=sum(y < x for x, y in observable)))


def describe(blocks):
    stable = [b for b in blocks if "matched" in b]
    changed = [b for b in blocks if "uniform" in b]
    by_arm = {k: arm_table([(b["off"], b[k]) for b in blocks if k in b])
              for k in ("matched", "uniform", "mixed")}
    # Cell labels are three delivery indicators, in Off / Uniform / Mixed order.
    full = {f"{i:03b}": 0 for i in range(8)}
    for b in changed:
        full["".join(str(success(b[k])) for k in ("off", "uniform", "mixed"))] += 1
    return dict(stable=len(stable), changed=len(changed), risk=sum(success(b["off"]) for b in changed),
                net=sum(map(effect, changed)), joint=full, arms=by_arm)


def writer_table(blocks):
    writers, links = defaultdict(list), defaultdict(list)
    for b in blocks:
        for arm, d in b.items():
            if arm == "off":
                continue
            writers[d["writer"]].append((b["off"], d))
            links[d["writer"], d["width"]].append((b["off"], d))
    crossings = []
    for (writer, width), pairs in sorted(links.items()):
        stable, = [(o, a) for o, a in pairs if a["arm"] == "matched"]
        stale = [(o, a) for o, a in pairs if a["arm"] != "matched"]
        if len(stale) != 2:
            raise ValueError("Incomplete author block")
        rescue = success(stable[1]) > success(stable[0])
        harmful = sum(success(o) and a["label"] == "assigned" for o, a in stale)
        crossings.append(dict(writer=writer, width=width, stable_rescue=rescue, assigned_losses=harmful))
    data = {}
    for writer, pairs in sorted(writers.items()):
        stable = [(o, a) for o, a in pairs if a["arm"] == "matched"]
        changed = [(o, a) for o, a in pairs if a["arm"] != "matched"]
        data[str(writer)] = dict(old=pairs[0][1]["old"], stable=arm_table(stable), changed=arm_table(changed))
    return dict(writers=data, crossovers=sum(c["stable_rescue"] and c["assigned_losses"] > 0 for c in crossings),
                tests=crossings)


def breakdown(blocks, key):
    grouped = defaultdict(list)
    for block in blocks:
        grouped[str(key(block["off"]))].append(block)
    return {k: describe(v) for k, v in sorted(grouped.items())}


def error_sites(b, arm):
    """Locate discrepancies in the submitted two-file product, not a hidden intention."""
    goal, actual = b[arm]["goal"], b[arm]["product"]
    if actual is None:
        return "absent"
    j = goal.index("2")
    stale, familiar = actual[j] != goal[j], actual[1-j] != goal[1-j]
    if stale and familiar:
        return "both"
    if stale:
        return "novel_only"
    return "familiar_only" if familiar else "none"


def aggregate(rows, stats, ledger):
    entries = detail(rows, stats, ledger)
    grouped = defaultdict(dict)
    for d in entries:
        grouped[d["scene"]][d["arm"]] = d
    blocks = [v for _, v in sorted(grouped.items())]
    changed = [b for b in blocks if "mixed" in b]
    stable = [b for b in blocks if "matched" in b]
    recount(changed, stats["registered"])
    if len(blocks) != len(stats["cells"]) or len(stable) != len(changed):
        raise ValueError("Unbalanced panel")
    results = describe(blocks)
    labels = {str(b["off"]["group"]) for b in blocks}
    conditions = defaultdict(list)
    for d in entries:
        conditions[("changed_" if "2" in d["goal"] else "stable_") + d["arm"]].append(d)
    return dict(
        overall=results, by_goal=breakdown(blocks, lambda d: d["goal"]),
        by_width=breakdown(blocks, lambda d: d["width"]),
        by_group=breakdown(blocks, lambda d: d["group"]),
        leave_out={k: describe([b for b in blocks if b["off"]["group"] != k]) for k in sorted(labels)},
        changed_side=breakdown(changed, lambda d: "east" if d["goal"][0] == "2" else "west"),
        familiar=breakdown(changed, lambda d: d["goal"].replace("2", "")),
        error_site={k: dict(Counter(error_sites(b, k) for b in changed)) for k in ("off", "uniform", "mixed")},
        repeats=dict(Counter(
            ("off_ok" if success(b["off"]) else "off_miss") + "_" +
            "".join(str(int(b[k]["label"] == "assigned")) for k in ("uniform", "mixed"))
            for b in changed)),
        crossed=writer_table(blocks), missing_bounds=sensitivity(changed),
        execution={k: dict(n=len(group), submitted=sum(d["product"] is not None for d in group),
                           catalog=sum(d["catalog"] for d in group), work=sum(d["work"] for d in group),
                           methods=dict(Counter(d["method"] for d in group if d["method"] is not None)),
                           workspaces=dict(Counter(d["workspace"] for d in group if d["workspace"] is not None)),
                           first=dict(Counter(str(d["first"]) for d in group if d["first"] is not None)))
                   for k, group in sorted(conditions.items())})
