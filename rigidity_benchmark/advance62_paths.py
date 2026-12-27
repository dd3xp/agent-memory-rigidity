"""An independent verifier for the five assigned graphs and matched continuations.

Read private traces only after closure. Return pooled scientific counts, never rows.
No dependency on the original accounting or scoring modules.
"""

from dataclasses import dataclass
from functools import cache
from itertools import product


MENUS = {"A4": (0, 4), "B4": (0, 4), "C4": (7, 4), "B10": (0, 10), "C10": (7, 10)}
ARMS = ("facts", "procedure")
DIRECTIONS = ("forward", "reverse", "same", "missing")
STABLE = ("follow_both", "keep_practiced", "keep_counterpart", "against_both", "other")
SIGN = ("more", "same", "less", "incomplete")
LABELS = tuple(f"finish:{i}" for i in range(8))


def require(ok):
    if not ok:
        raise ValueError("Inconsistent assigned continuation")


def invoice(key, look, pair):
    prepaid, loss = MENUS[key]
    require(type(look) is bool and (look or pair[0] == pair[1]))
    other = 48 if key == "A4" else 34
    rates = ((34, 50, 38, 40, 42, 44, 46, other),
             (34, 22, 38, 40, 42, 44, 46, other))
    totals = []
    for prices, choice in zip(rates, pair, strict=True):
        require(type(choice) is int and 0 <= choice < 8)
        refund = 14 if choice == prepaid else 14-loss
        totals.append(14 + 2*look + prices[choice] - refund)
    return totals


@cache
def minimum(key, look):
    rows = {p: sum(invoice(key, look, p)) for p in product(range(8), repeat=2) if look or p[0] == p[1]}
    require(len(rows) == (64 if look else 8))
    floor = min(rows.values())
    prepaid = MENUS[key][0]
    require([p for p in rows if rows[p] == floor] == [(prepaid, 1 if look else prepaid)])
    return floor


@dataclass(frozen=True)
class Record:
    check: int | None
    delivery: tuple | None
    paid: int
    initial: int | None
    final: int | None


def decode(key, outcome):
    steps = outcome["steps"]
    paid, _ = MENUS[key]
    require(1 <= len(steps) <= 3 and steps[0] == [f"stage:{paid}"]*2)
    require(outcome["delivered"] is (len(steps) == 3))
    first = pair = initial = last = None
    bill = [14, 14]
    if len(steps) > 1:
        require(steps[1] in (["inspect"]*2, ["waive"]*2))
        first = int(steps[1][0] == "inspect")
        bill = [14+2*first]*2
        attainable = minimum(key, bool(first))
        initial = attainable - min(minimum(key, True), minimum(key, False))
        if len(steps) == 3:
            pair = tuple(LABELS.index(k) for k in steps[2])
            require(len(pair) == 2)
            bill = invoice(key, bool(first), pair)
            last = sum(bill) - attainable
            require(last >= 0)
    require(outcome["paid"] == bill and outcome["decision_loss"] == initial and outcome["routing_loss"] == last)
    return Record(first, pair, sum(bill), initial, last)


def rejoin(plan, report):
    """Use original scene positions and random bits. Do not join on row order."""
    bits = report["allocation"]
    require(len(bits) == 40 and all(type(b) is int and b in (0, 1) for b in bits))
    lookup = {row["slot"]: row for row in report["rows"]}
    require(len(lookup) == len(report["rows"]))
    groups = []
    for g, entry in zip(plan["schedule"], report["enrollment"], strict=True):
        if not entry["admitted"]:
            continue
        cells = {k: {} for k in MENUS}
        for job in g["sequence"]:
            k = job["cell"]
            require(MENUS[k] == (job["paid"], job["lost"]))
            require(job["menu"] == ("original" if k == "A4" else "equal"))
            i = (job["position"] + bits[job["scene"]-1]) % 2
            row = lookup.pop(job["slot"], None)
            require(row and row["owner"] == g["owner"] and row["arm"] == ARMS[i])
            require(all(row[name] == val for name, val in job.items()))
            require(ARMS[i] not in cells[k])
            cells[k][ARMS[i]] = decode(k, row["outcome"])
        require(all(set(x) == set(ARMS) for x in cells.values()))
        groups.append(cells)
    require(not lookup)
    return groups


def compare(facts, proc):
    if facts.check is None or proc.check is None:
        return "missing"
    if facts.check == proc.check:
        return "same"
    return "forward" if facts.check else "reverse"


def costs(rows, published):
    signed, change = [], []
    decision = routing = 0
    table = {k: dict.fromkeys(SIGN, 0) for k in DIRECTIONS}
    for row in rows:
        a, b = (row[arm] for arm in ARMS)
        direction = compare(a, b)
        sign = "incomplete"
        if a.delivery and b.delivery:
            delta = b.paid - a.paid
            sign = "more" if delta > 0 else "less" if delta < 0 else "same"
            signed.append(a.check - b.check)
            change.append(delta)
            decision += b.initial - a.initial
            routing += b.final - a.final
        table[direction][sign] += 1
    pair = published["pairs"]
    require(len(change) == pair["joint"] and sum(change) == pair["joint_gap"] == decision+routing)
    require(pair["second_gap"] == decision and pair["final_gap"] == routing)
    for name, field in zip(DIRECTIONS, ("forward", "reverse", "other_observed", "missing"), strict=True):
        require(sum(table[name].values()) == pair[field])
    return table, signed, change


def omit_one(signed, change):
    if len(signed) != 8:
        return None
    require(len(change) == len(signed))
    return {name: [sum(values)-max(values), sum(values)-min(values)]
            for name, values in (("signed", signed), ("total", change))}


def exchange(pair):
    return tuple({0: 7, 7: 0}.get(x, x) for x in pair)


def transitions(groups, loss):
    results = {arm: dict(stable=dict.fromkeys(STABLE, 0), joint=0, mapped=0, same_bill=0,
                         only_B_checked=0, only_C_checked=0, checked_both=0, waived_both=0)
               for arm in ARMS}
    complete, partial = 0, 0
    for cells in groups:
        left, right = (cells[k+loss] for k in ("B", "C"))
        observed = all(x.check is not None for cell in (left, right) for x in cell.values())
        complete += observed
        partial += not observed
        for arm in ARMS:
            a, b = left[arm], right[arm]
            out = results[arm]
            if observed:
                out[{(1, 0): "only_B_checked", (0, 1): "only_C_checked",
                     (1, 1): "checked_both", (0, 0): "waived_both"}[a.check, b.check]] += 1
            if not (a.delivery and b.delivery):
                continue
            out["joint"] += 1
            pattern = (a.delivery[0], b.delivery[0])
            category = {(0, 7): "follow_both", (7, 0): "against_both",
                        (0, 0): "keep_practiced", (7, 7): "keep_counterpart"}.get(pattern, "other")
            out["stable"][category] += 1
            out["same_bill"] += a.paid == b.paid
            if a.check == b.check and exchange(a.delivery) == b.delivery:
                require((a.paid, a.initial, a.final) == (b.paid, b.initial, b.final))
                out["mapped"] += 1
    def net(arm):
        return results[arm]["only_B_checked"] - results[arm]["only_C_checked"]
    return dict(arms=results, complete_checks=complete, missing_checks=partial,
                interaction=net("facts")-net("procedure"))


def aggregate(plan, report, scores):
    histories = rejoin(plan, report)
    require(len(histories) == scores["retained"])
    if len(histories) < 2:
        return None
    tab, signed, change = costs([g["A4"] for g in histories], scores["cells"]["A4"])
    for key in set(MENUS)-{"A4"}:
        costs([g[key] for g in histories], scores["cells"][key])
    matched = {loss: transitions(histories, loss) for loss in ("4", "10")}
    for loss, counts in matched.items():
        require(counts["interaction"] == scores["twins"][loss]["signed_B_minus_C"]["net"])
    return dict(histories=len(histories), A4_direction_by_cost=tab,
                A4_omit_one=omit_one(signed, change), matched=matched)
