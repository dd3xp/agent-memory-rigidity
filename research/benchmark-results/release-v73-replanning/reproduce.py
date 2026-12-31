"""Check aggregate counts, signed contrasts, costs and the registered 20-slot family."""
import json
from fractions import Fraction
from math import comb
from pathlib import Path

AIDS = ("none", "feasible", "priced")
PAIRS = {"natural": ("facts", "procedure"), "wording": ("record", "instruction")}
PANELS = {"g35-rollup", "g35-route", "l56-rollup"}
CHANGES = {"show_plans": (0, 1), "show_prices": (1, 2), "show_both": (0, 2)}


def check(value):
    if not value:
        raise ValueError("Inconsistent registered counts")


def census(data, n):
    check(set(data) == {"stable", "reversed"})
    for price, levels in data.items():
        check(set(levels) == set(AIDS))
        for block in levels.values():
            for arm in block["arms"].values():
                delivered = arm["delivered"]
                check(arm["n"] == n == delivered + arm["absent"] + arm["rejected"])
                check(arm["old"] == (arm["best"] if price == "stable" else delivered-arm["best"]))
                check(arm["accepted_charges"] == 34*delivered - 12*arm["best"])
            for name, (x, y) in PAIRS.items():
                a, b = (block["arms"][c] for c in (x, y))
                p = block["pairs"][name]
                joint = p["joint"]
                check(joint + p["lost_delivery"] == a["delivered"])
                check(joint + p["gained_delivery"] == b["delivered"])
                check(p["delta_old"] == b["old"]-a["old"])
                check(p["more_expensive"] + p["cheaper"] <= joint <= n)
                net = p["more_expensive"] - p["cheaper"]
                check(p["net_cost"] == 12*net)
                check(p["net_bounds"] == [net-(n-joint), net+(n-joint)])
                check(p["mean_cost_difference"] == (12*net/joint if joint else None))


def sign_test(test, total):
    hist = {int(k): v for k, v in test["histogram"].items()}
    check(set(hist) == set(range(-2, 3)) and sum(hist.values()) == 64)
    check(all(type(v) is int and v >= 0 for v in hist.values()))
    check(sum(k*v for k, v in hist.items()) == total == test["total"])
    pos, neg = hist[1]+hist[2], hist[-1]+hist[-2]
    check((pos, neg, hist[0]) == (test["pos"], test["neg"], test["tied"]))
    tail = sum(comb(pos+neg, i) for i in range(min(pos, neg)+1))
    p = min(Fraction(1), Fraction(2*tail, 2**(pos+neg)))
    check(float(p) == test["sign_p"])
    return p


def reproduce(data):
    panels = data["complete"]
    check(set(panels) == PANELS)
    tests = {}
    for cell, panel in panels.items():
        census(panel["assigned"], 64)
        for position in ("old_first", "old_last"):
            census(panel["by_position"][position], 32)
        levels = panel["assigned"]["reversed"]
        effects = [levels[z]["pairs"]["natural"]["delta_old"] for z in AIDS]
        totals = {k: levels["none"]["pairs"][k]["delta_old"] for k in PAIRS}
        totals.update({name: effects[i]-effects[j] for name, (i, j) in CHANGES.items()})
        check(set(panel["tests"]) == set(totals))
        for name, value in totals.items():
            test = panel["tests"][name]
            tests[cell, name] = sign_test(test, value)
    # The excluded panel retains all five positions at one.
    running = Fraction(0)
    for index, (key, p) in enumerate(sorted(tests.items(), key=lambda item: item[1])):
        running = min(Fraction(1), max(running, p*(20-index)))
        test = panels[key[0]]["tests"][key[1]]
        check(float(running) == test["holm_p"])
        check(test["positive"] == (running <= Fraction(1, 20) and
                                   test["pos"] > test["neg"] and test["total"] > 0))
    census(data["writer_sensitivity"], 63)
    for stage, n, bounds in (("prefix", 697, (-35, 35)), ("combined", 1535, (0, 1))):
        panel = data["incomplete"][stage]
        check(panel["decisions"] == n and panel["planned"] == 1536)
        bound = panel["bounds"]["natural"]
        check((bound["min_total"], bound["max_total"]) == bounds)
        check(sum(a["n"] for prices in panel["observed"].values() for z in prices.values()
                  for a in z["arms"].values()) == n)
    check(len(tests) == 15 and sum(data["attempts"].values()) == 6928)
    return {f"{c}/{k}": panels[c]["tests"][k]["holm_p"] for c, k in sorted(tests)}


if __name__ == "__main__":
    print(json.dumps(reproduce(json.loads(Path(__file__).with_name("counts.json").read_bytes()))))
