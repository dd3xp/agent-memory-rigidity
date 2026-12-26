"""Cross-check anonymous tariff summaries against published marginal tables."""

from itertools import product

from .evidence_units import DATA, require
from .aggregate_review import rows
from . import price_ladders as paths

PRICES = paths.ROOT / paths.PILOT
STOPPED = paths.ROOT / paths.STOPPED
EXCHANGE = paths.ROOT / paths.EXCHANGE

ROOT = DATA.parent / "tariff-roles"
SOURCES = ("v44", "v45", "v46_from22", "v46_from34")
PANELS = ("single", "multiple", "all")
PHASES = ("stable", "changed")


def table(name, keys):
    result = {}
    for row in rows(ROOT / (name + ".csv")):
        key = tuple(row.pop(k) for k in keys.split())
        require(key not in result, "Repeated aggregate")
        result[key] = {k: int(value) for k, value in row.items()}
    return result


def total(records, field):
    return sum(int(r[field]) for r in records)


def cross_check(prices, repeated):
    # Pilot margins contain the paired delivery table and exact old-plan overlap.
    for r in rows(PRICES / "outcomes.csv"):
        p = prices["v44", r["options"], "stable" if r["schedule"] == "stable" else "changed"]
        for field, earlier in (("pairs", "pairs"), ("rescue", "note_only_delivers"),
                               ("failure", "off_only_delivers"), ("both", "both_deliver"),
                               ("exposed_best", "note_best"), ("off_best", "off_best"),
                               ("joint_gap", "joint_excess_difference")):
            require(p[field] == int(r[earlier]), "Pilot mismatch")
        for arm, field in (("note", "exposed_old"), ("off", "off_old")):
            require(p[field] == int(r[arm + "_only_old"]) + int(r["both_old"]), "Old count")

    # The only single observed arm in the interrupted panel is an optimal off decision.
    data = rows(STOPPED / "execution-counts.csv")
    require(len(data) == 32 and total(data, "n") == 175, "Interrupted coverage")
    for group, period in product(PANELS[:2], PHASES):
        p = prices["v45", group, period]
        for arm, name in (("note", "exposed"), ("off", "off")):
            selected = [r for r in data if r["arm"] == arm
                        and (r["schedule"] == "stable") == (period == "stable")
                        and (r["ledger"] == "growing" and int(r["width"]) > 1)
                        == (group == "multiple")]
            unmatched = p[name + "_only"]
            require(total(selected, "n") == p["pairs"] + unmatched, "Coverage by arm")
            if unmatched:
                require(arm == "off" and group == "single" and period == "stable"
                        and unmatched == 1, "Unexpected partial observation")
                partial = next(r for r in selected if r["ledger"] == "flat" and r["width"] == "3")
                require(partial["n"] == partial["optimal"] == partial["old"], "Ambiguous off")
            for old, new in (("optimal", "_best"), ("old", "_old")):
                require(total(selected, old) == p[name + new] + unmatched, "Observed arm")
            delivered = p["both"] + p["rescue" if arm == "note" else "failure"]
            require(total(selected, "delivered") == delivered + unmatched, "Deliveries")

    # Reindex the originally public current-price labels to original writers.
    actions = rows(EXCHANGE / "actions.csv")
    for period in PHASES:
        for label, key in (("costly_history", "v46_from34"), ("cheap_history", "v46_from22")):
            if period == "changed":
                key = "v46_from22" if key == "v46_from34" else "v46_from34"
            p = prices[key, "multiple", period]
            group = {r["arm"]: r for r in actions if r["width"] == "multiple"
                     and r["prices"] == period}
            require(p["pairs"] == p["both"] == int(group[label]["n"]) == 18, "Coverage")
            require(p["exposed_best"] == int(group[label]["optimal"])
                    and p["off_best"] == int(group["off"]["optimal"]), "Incorrect price roles")
            require(p["joint_gap"] == int(group[label]["charged"]) - int(group["off"]["charged"]),
                    "Charge gap")
        a, b = (prices[k, "single", period] for k in SOURCES[2:])
        unique = [r for r in actions if r["width"] == "1" and r["prices"] == period]
        require(a["off_best"] == b["off_best"] == total(
                [r for r in unique if r["arm"] == "off"], "optimal"), "Shared reference")
        require(a["exposed_best"] + b["exposed_best"] == total(
                [r for r in unique if r["arm"] != "off"], "optimal"), "Unique solution")
    persist = rows(EXCHANGE / "persistence.csv")
    for key in SOURCES[2:]:
        history = [r for r in persist if key.endswith(r["original_fee"]) and r["group"] == "history"]
        require(total(history, "both") == repeated[key, "multiple"]["both"], "Repetition")

    for panel, key, period in (("v44_up", "v44", "changed"), ("v45_up", "v45", "changed"),
                               ("v46_up", "v46_from22", "changed"),
                               ("v46_same", "v46_from34", "stable")):
        steps = [r for r in rows(DATA.parent / "price-ladders" / "conditions.csv")
                 if r["panel"] == panel and r["scope"] == "available"]
        p = prices[key, "multiple", period]
        for old, new in (("pairs", "pairs"), ("old", "exposed_old"), ("blank_old", "off_old"),
                         ("from_old", "old_gap"), ("joint_gap", "joint_gap")):
            require(total(steps, old) == p[new], "Different ladder margin")


def check_counts(p, r, a, b):
    n = p["complete"]
    require(n <= p["planned"], "Coverage")
    require(0 <= p["help_in"] <= min(p["helped"], p["eligible"])
            and 0 <= p["harm_in"] <= min(p["hurt"], p["eligible"]), "Eligibility")
    require(p["helped"] <= p["can_help"] <= n and p["hurt"] <= p["can_hurt"] <= n,
            "Impossible opportunity count")
    require(max(0, p["can_help"] + p["can_hurt"] - n) <= p["eligible"]
            <= min(p["can_help"], p["can_hurt"]), "Impossible joint support")
    for lo, hi, x, y, base in (
        ("min_both", "max_both", p["help_in"], p["harm_in"], p["eligible"]),
        ("unrestricted_min", "unrestricted_max", p["helped"], p["hurt"], n),
    ):
        require(p[lo] == max(0, x + y - base) and p[hi] == min(x, y), "Marginal limits")
        require(p[lo] <= p["both"] <= p[hi], "Impossible joint count")
    require(p["strict"] <= min(p["both"], p["net_flip"], p["help_to_old_loss"]),
            "Inconsistent sign criterion")
    if r is not None:
        require(n == r["complete"] and p["planned"] == r["planned"], "Cell denominator")
        require(p["helped"] <= a["gain"] and p["hurt"] <= b["loss"], "Unpaired events")


def check_charges(costs):
    # Each unique unexposed decision contributes once even in the two-history design.
    fees = table("charges", "study panel prices arm")
    require(len(fees) == 28, "Wrong fee ledger size")
    for n, count in (("44", 192), ("45", 175), ("46", 144)):
        group = [r for k, r in fees.items() if k[0] == n]
        require(total(group, "n") == count == total(group, "submitted"), "Observation count")
        for scope, phase in product(PANELS[:2], PHASES):
            arms = (("note", "v" + n),) if n != "46" else (
                ("from22", "v46_from22"), ("from34", "v46_from34"))
            y = fees[n, scope, phase, "off"]
            for arm, key in arms:
                x = fees[n, scope, phase, arm]
                m = costs[key, scope, phase]
                require(x["n"] == m["pairs"] + m["exposed_only"]
                        and y["n"] == m["pairs"] + m["off_only"], "Unpaired arm")
                require(x["delivered"] == m["both"] + m["rescue"]
                        and y["delivered"] == m["both"] + m["failure"] + m["off_only"],
                        "Matched deliveries")
                if m["pairs"] == m["both"] and x["n"] == y["n"]:
                    require(x["charged"] - y["charged"] == m["joint_gap"], "Price gap")
            if n == "45":
                earlier = [r for r in rows(STOPPED / "execution-counts.csv")
                           if (r["schedule"] == "stable") == (phase == "stable")
                           and (r["ledger"] == "growing" and int(r["width"]) > 1)
                           == (scope == "multiple")]
                for arm in ("note", "off"):
                    a = fees[n, scope, phase, arm]
                    previous = [r for r in earlier if r["arm"] == arm]
                    require(a["charged"] == total(previous, "price")
                            and a["rejected_charge"] == total(previous, "rejected_price"),
                            "Interrupted charges")
            if n == "46":
                earlier = [r for r in rows(EXCHANGE / "actions.csv") if r["prices"] == phase
                           and r["width"] == ("multiple" if scope == "multiple" else "1")]
                require(total(earlier, "charged") == y["charged"] + sum(
                    fees[n, scope, phase, arm]["charged"] for arm, _ in arms), "Exchange charges")


def check():
    costs = table("contrasts", "source panel prices")
    persisted = table("persistence", "source panel")
    roles = table("roles", "source panel unit direction measure")
    bounds = table("bounds", "source panel unit direction measure metric")
    require(set(costs) == set(product(SOURCES, PANELS, PHASES)), "Missing comparison")
    require(set(persisted) == set(product(SOURCES, PANELS)), "Missing repeat information")
    require(set(roles) == set(product(SOURCES, PANELS, ("cell", "history"),
                                      ("forward", "reverse"), ("own", "any"))), "Missing role")
    cross_check(costs, persisted)
    check_charges(costs)
    for p in costs.values():
        require(p["pairs"] + p["off_only"] + p["exposed_only"] + p["unknown"] == p["planned"],
                "Partial observations dropped")
        require(p["pairs"] == p["rescue"] + p["failure"] + p["neither"] + p["both"]
                and p["both"] == p["equal"] + p["saving"] + p["premium"], "Delivery table")
        require(p["gain"] == p["rescue"] + p["saving"] and p["loss"] == p["failure"] + p["premium"]
                and p["net"] == p["gain"] - p["loss"], "Comparison arithmetic")
        require(p["can_gain"] == p["pairs"] - p["off_best"], "Reference ceiling")
    for (src, scope), r in persisted.items():
        a, b = (costs[src, scope, k] for k in PHASES)
        require(r["planned"] == r["complete"] + r["stable_only"] + r["changed_only"] + r["neither"]
                and a["pairs"] == r["complete"] + r["stable_only"]
                and b["pairs"] == r["complete"] + r["changed_only"], "Tariff coverage")
        x = roles[src, scope, "cell", "forward", "own"]
        require(sum(r[k] for k in ("rescue_to_premium", "saving_to_premium",
                                    "rescue_to_failure", "saving_to_failure")) == x["both"],
                "Price and delivery transitions")
        require(x["both"] <= r["both"] - r["no_gain"]
                and r["no_gain_premium"] <= min(r["premium"], r["no_gain"]), "Repeat events")
        if scope == "all":
            for tab, keys in ((costs, [(k,) for k in PHASES]), (persisted, [()])):
                for suffix in keys:
                    for field, value in tab[(src, scope) + suffix].items():
                        require(value == sum(tab[(src, part) + suffix][field] for part in PANELS[:2]),
                                "Non-additive panel counts")
    for (src, scope, unit, direction, measure), p in roles.items():
        r = persisted[src, scope] if unit == "cell" else None
        sides = PHASES if direction == "forward" else PHASES[::-1]
        a, b = (costs[src, scope, k] for k in sides)
        check_counts(p, r, a, b)
        if r and measure == "own":
            require(p["strict"] == p["both"], "One comparison per regime in each cell")
        if measure == "any":
            strict = roles[src, scope, unit, direction, "own"]
            require(p["strict"] == strict["strict"] and p["net_flip"] == strict["net_flip"],
                    "Sign checks must be invariant")
            require(strict["both"] <= p["help_to_old_loss"] <= p["both"], "Nested events")
    expected = set()
    for key, row in roles.items():
        if row["planned"] > row["complete"]:
            expected.update(key + (field,) for field in row if field not in
                            ("planned", "complete", "min_both", "max_both",
                             "unrestricted_min", "unrestricted_max"))
    for key, row in persisted.items():
        if row["planned"] > row["complete"]:
            expected.update(key + ("cell", "repeat", "own", field) for field in row
                            if field not in ("planned", "complete", "stable_only",
                                             "changed_only", "neither"))
    require(expected == set(bounds), "Missing or unexpected bounds")
    for (src, scope, unit, direction, measure, metric), limits in bounds.items():
        require(src == "v45", "Only one panel was interrupted")
        p = (persisted[src, scope] if direction == "repeat" else
             roles[src, scope, unit, direction, measure])
        require(p[metric] <= limits["minimum"] <= limits["maximum"]
                <= p[metric] + p["planned"] - p["complete"], "Completion range")
    return len(costs), len(persisted), len(roles), len(bounds)


if __name__ == "__main__":
    print(check())
