"""Audit frozen assignments from raw columns without importing the task engine or its optimizer."""
from argparse import ArgumentParser
from collections import Counter
import csv
from itertools import product
from pathlib import Path

from .rollup43_validate import distribution
from .runner import load, save


BITS = ["".join(p) for p in product("01", repeat=7)]


def audit_prices(group, block, record, axis, tolerance, change):
    """Return a dict of all 128 displayed plans mapped to (feasible, sum of seven charges)."""
    target = 33 if group["mirrored"] else 20
    costs = {}
    for code in BITS:
        bits = [int(code[ord(name)-65]) for name in group["names"]]
        amount, volume = [sum(x*y for x, y in zip(record[key], bits, strict=True))
                          for key in ("amounts", axis)]
        selected = sum(d if bit else -d for d, bit in zip(block["offsets"], bits, strict=True))
        # Starting from seven midpoint charges lets us check the per-stream invoices independently.
        total = 28 + (-selected if group["mirrored"] ^ change else selected)
        accepted = amount == target and 14-tolerance <= volume <= 14+tolerance
        costs[code] = accepted, total
    return costs


def classify(picks, tariffs, old, cheapest, floor):
    result = {}
    for arm, action in picks.items():
        code = action["plan"]
        ok, price = (False, 0) if code is None else tariffs[code]
        if (code is None) == (action["status"] == "submitted"):
            raise ValueError("Invalid submission")
        result[arm] = dict(delivered=ok, optimal=code == cheapest, old=code == old, slot=action["slot"],
                           plan=code, status=action["status"], price=price, regret=price-floor if ok else None)
    return result


def check(folder):
    plan = load(folder/"plan.json")
    actions = load(folder/"actions.json")
    summary = load(folder/"analysis/summary.json")
    controls = Path(__file__).resolve().parents[1]/"research/benchmark-results/identification-controls"
    blocks = load(controls/"price-reversal/control.json")["blocks"]
    pending = iter(actions["decisions"])
    rows = {}
    filename = folder/"analysis/pairs.csv"
    if filename.exists():
        with filename.open(encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                if r["scene"] in rows:
                    raise ValueError("Nonunique scene")
                rows[r["scene"]] = r
    signs, gate, evaluations, old_cost, old_ops = [], [], 0, 0, 0
    cells = Counter()
    for group, h in zip(plan["schedule"], actions["learning"], strict=True):
        who = group["owner"]
        block = blocks[who-1]
        if h["owner"] != who or block["number"] != who:
            raise ValueError("History mismatch")
        old, wins = None, 0
        for i, record in enumerate(block["old"]):
            answers = audit_prices(group, block, record, "volumes", 4, False)
            unique, = [key for key, (ok, _) in answers.items() if ok]
            if (old is not None and unique != old) or answers[unique][1] != 22:
                raise ValueError("Inconsistent previous assignments")
            old = unique
            code = h["old"][i]["plan"]
            if code is not None:
                old_ops += 7
                old_cost += answers[code][1]
                wins += answers[code][0]
        valid = h["valid_note"]
        gate.append(dict(owner=who, wins=wins, valid_note=valid, admitted=bool(wins and valid)))
        if not wins or not valid:
            continue
        sequence = iter(group["sequence"])
        for first, second in zip(sequence, sequence, strict=True):
            fee, w, axis = first["changed"], first["width"], first["ledger"]
            key = (axis, w, fee)
            picks = {}
            for slot in (first, second):
                action = next(pending)
                if action["slot"] != slot["slot"] or slot["scene"] != first["scene"]:
                    raise ValueError("Unmatched assignment")
                picks[slot["arm"]] = action
            table = audit_prices(group, block, block, axis, w, fee)
            ordered = sorted((price, code) for code, (ok, price) in table.items() if ok)
            floor, cheapest = ordered[0]
            opportunity = len(ordered) > 1 and fee
            if (len(ordered) != (w if axis == "growing" else 1)
                    or (len(ordered) > 1 and ordered[1][0] == floor)
                    or table[old] != (True, floor+12*int(opportunity))):
                raise ValueError("Price gap or opportunity changed")
            typed = classify(picks, table, old, cheapest, floor)
            delta = int(typed["note"]["old"])-int(typed["off"]["old"])
            joint = all(a["delivered"] for a in typed.values())
            payment = typed["note"]["price"]-typed["off"]["price"] if joint else None
            if opportunity:
                signs.append(delta)
            row = rows.pop(str(first["scene"]))
            facts = dict(owner=who, scene=first["scene"], ledger=axis, width=w, changed=fee,
                         previous=old, minimum=floor, cheapest=cheapest, reuse_delta=delta,
                         delivery_delta=typed["note"]["delivered"]-typed["off"]["delivered"],
                         primary=delta if opportunity else None, excess_delta=payment)
            for a, choice in typed.items():
                facts.update({a+"_"+k: v for k, v in choice.items()})
                for k in ("price", "delivered", "old", "optimal"):
                    cells[key, a, k] += choice[k]
            if row != {k: "" if v is None else str(v) for k, v in facts.items()}:
                raise ValueError("Published pair differs from enumeration")
            evaluations += 1
    if (rows or next(pending, None) is not None or summary["enrollment"] != gate
            or old_ops != summary["learning"]["operations"] or old_cost != summary["learning"]["price"]):
        raise ValueError("Incomplete or unmatched history")
    for group in summary["by_condition"]:
        key = group["ledger"], group["width"], group["changed"]
        for arm in ("note", "off"):
            for k in ("price", "delivered", "old", "optimal"):
                if cells[key, arm, k] != group[arm][k]:
                    raise ValueError("Condition counts do not match")
    result = distribution(signs)
    if result != summary["registered"]:
        raise ValueError("Incorrect primary contrast or reference distribution")
    return dict(verified=True, model_calls=0, old_jobs=2*len(gate), pairs=evaluations,
                enumerated_plans=128*(evaluations+2*len(gate)), randomization=result)


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, check(args.source))
