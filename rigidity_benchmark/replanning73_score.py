"""Fixed contrasts for v73. Inputs are locally replayed histories, never new model calls."""
from collections import Counter, defaultdict
from math import comb

from . import replanning73_design as d
from . import structure72_design as tasks
from .schedule_offers import require
from .structure72_score import holm

COMPARISONS = {"natural": ("facts", "procedure"), "wording": ("record", "instruction")}
MAIN = ("natural", "wording", "show_plans", "show_prices", "show_both")


def direction(values):
    """Exact two-sided sign test on non-tied histories. Report sizes separately."""
    pos = sum(x > 0 for x in values)
    neg = sum(x < 0 for x in values)
    n = pos + neg
    tail = sum(comb(n, i) for i in range(min(pos, neg) + 1))
    return dict(histogram={str(i): values.count(i) for i in range(-2, 3)},
                pos=pos, neg=neg, tied=len(values)-n, total=sum(values),
                sign_p=min(1., 2 * tail / (2 ** n)))


def measures(rows, optimal=22):
    good = [x for x in rows if x["ok"]]
    rejected = [x for x in rows if x["submitted"] and not x["ok"]]
    return dict(n=len(rows), delivered=len(good), best=sum(x["cost"] == optimal for x in good),
                old=sum(x["old"] for x in good), rejected=len(rejected),
                absent=len(rows) - len(good) - len(rejected),
                rejection_charges=sum(x["cost"] for x in rejected),
                accepted_charges=sum(x["cost"] for x in good))


def paired(controls, treatments):
    pairs = list(zip(controls, treatments, strict=True))
    joint = [(x, y) for x, y in pairs if x["ok"] and y["ok"]]
    harm = sum(x["cost"] < y["cost"] for x, y in joint)
    help_ = sum(x["cost"] > y["cost"] for x, y in joint)
    missing = len(pairs) - len(joint)
    excess = sum(y["cost"] - x["cost"] for x, y in joint)
    require(excess == 12 * (harm - help_))
    return dict(joint=len(joint), more_expensive=harm, cheaper=help_, net_cost=excess,
                mean_cost_difference=excess/len(joint) if joint else None,
                gained_delivery=sum(not x["ok"] and y["ok"] for x, y in pairs),
                lost_delivery=sum(x["ok"] and not y["ok"] for x, y in pairs),
                net_bounds=[harm-help_-missing, harm-help_+missing],
                delta_old=sum(y["old"] - x["old"] for x, y in pairs))


def summarize(blocks):
    data, effects = {}, {}
    for price in (False, True):
        level = data["reversed" if price else "stable"] = {}
        for aid in d.AIDS:
            rows = {a: [b[price, aid, a] for b in blocks] for a in d.ARMS}
            pairs = {name: paired(rows[c], rows[t]) for name, (c, t) in COMPARISONS.items()}
            level[aid] = dict(arms={a: measures(v) for a, v in rows.items()}, pairs=pairs)
            if price:
                for name, (c, t) in COMPARISONS.items():
                    effects[name, aid] = [b[price, aid, t]["old"] - b[price, aid, c]["old"] for b in blocks]
    def change(a, b):
        return [x - y for x, y in zip(effects["natural", a], effects["natural", b], strict=True)]
    tests = {name: direction(effects[name, "none"]) for name in COMPARISONS}
    tests.update(show_plans=direction(change("none", "feasible")),
                 show_prices=direction(change("feasible", "priced")),
                 show_both=direction(change("none", "priced")))
    for label, before, after in (("show_plans", "none", "feasible"),
                                 ("show_prices", "feasible", "priced"),
                                 ("show_both", "none", "priced")):
        controls = [b for b in blocks if all(b[True, z, a]["ok"]
                    for z in (before, after) for a in ("facts", "procedure"))]
        def net(z):
            return sum(b[True, z, "procedure"]["old"] - b[True, z, "facts"]["old"] for b in controls)
        tests[label]["joint_four"] = dict(n=len(controls), before=net(before), after=net(after))
    return data, tests


def accounting(plan, report):
    labels = {k: v["phase"] for k, v in d.slots(plan).items()}
    for g in plan["groups"]:
        for r in g["sequence"]:
            labels[r["slot"]] = "/".join(["reversed" if r["changed"] else "stable", r["aid"], r["arm"]])
    totals = defaultdict(Counter)
    for call in report["audit"]:
        phase = labels.pop(call["slot"])
        attempts = call["physical_attempts"]
        require(call["model"] == plan["model"] and attempts)
        for i, a in enumerate(attempts):
            bucket = totals[phase if i == len(attempts)-1 else "prior_attempts"]
            bucket["calls"] += 1
            bucket["status_" + str(a["status"])] += 1
            for k in ("input_tokens", "output_tokens", "reasoning_tokens"):
                v = a["usage"][k]
                if v is None:
                    bucket[k + "_unknown"] += 1
                else:
                    require(type(v) is int and v >= 0)
                    bucket[k + "_reported"] += v
    require(not labels and sum(r["calls"] for r in totals.values()) <= d.PHYSICAL)
    return dict(totals)


def score(cell, report):
    plan = d.build(cell)
    lookup = {row["slot"]: row for row in report["rows"]}
    require(len(lookup) == len(report["rows"]) == d.N * 24)
    blocks, complete, practice = [], [], Counter()
    by_position = [[], []]
    for g, h in zip(plan["groups"], report["histories"], strict=True):
        require(g["owner"] == h["owner"] and len(h["old"]) == 2)
        a, alt = tasks.anchors(g)
        cases = {}
        for r in g["sequence"]:
            row = lookup.pop(r["slot"])
            require(row["owner"] == g["owner"])
            x = row["result"]
            action = x["plan"]
            valid = action in (a, alt)
            require(x["delivered"] == valid)
            if valid:
                require(x["cost"] == (34 if (action == a) == r["changed"] else 22))
            cases[r["changed"], r["aid"], r["arm"]] = dict(
                old=int(action == a), ok=valid, submitted=action is not None,
                cost=x["cost"] if action is not None else None)
        require(set(cases) == set(d.CONDITIONS))
        blocks.append(cases)
        by_position[g["first"]].append(cases)
        wins = sum(x["delivered"] for x in h["old"])
        natural = h["notes"]["procedure"] is not None
        practice["successes_" + str(wins)] += 1
        practice["natural"] += natural
        practice["cards"] += bool(wins)
        if natural and wins:
            complete.append(cases)
    require(not lookup and len(blocks) == d.N)
    assigned, tests = summarize(blocks)
    positions = {label: summarize(rows)[0] for label, rows in zip(("old_first", "old_last"), by_position)}
    return dict(practice=practice, assigned=assigned, by_position=positions, all_materials_n=len(complete),
                all_materials=summarize(complete)[0] if complete else None,
                tests=tests, usage=accounting(plan, report))


def finalize(results):
    require(set(results) == set(d.CELLS))
    raw = {(c, key): results[c]["tests"][key]["sign_p"] if results[c] is not None else 1.
           for c in results for key in MAIN}
    adjusted = holm(raw)
    for c, summary in results.items():
        if summary is None:
            continue  # Reserved slots for panels with audited missing data, never an observed p-value.
        for key, info in summary["tests"].items():
            info["holm_p"] = adjusted[c, key]
            info["positive"] = info["holm_p"] <= .05 and info["pos"] > info["neg"] and info["total"] > 0
    return dict(study=d.STUDY, cells=results, family=len(raw))
