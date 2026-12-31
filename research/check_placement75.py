"""Independent recount for placement-v75 after private receipt replay.

Read only the verified plan, scored actions and audit ledger. The checker does
not import the generator, simulator, primary scorer or any model client.
"""
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

N = 256
MATERIAL = ("facts", "procedure")
WHERE = ("early", "near")
PRICES = ("stable", "changed")
CELLS = set(product(PRICES, MATERIAL, WHERE))
STATES = ("old", "other", "absent", "rejected", "unknown")
FEES = (-1, -1, 1, 1, 0, 1, 3)


def check(ok):
    if not ok:
        raise ValueError("Placement evidence and signed-off totals do not agree")


def _result(g, action, *, changed=False, practice=None):
    """Rebuild the two totals and seven fees in canonical stream order."""
    bits = action["plan"]
    if bits is None:
        check(action["status"] in ("blocked", "output_limit", "invalid"))
        check(not action["delivered"] and action["cost"] == action["operations"] == 0)
        check(action["charges"] == {} and action["totals"] is None)
        return "absent", 0
    check(action["status"] == "submitted" and action["operations"] == len(bits) == 7)
    check(set(bits) <= {"0", "1"})
    chosen = {g["names"].index(k) for k, bit in zip("ABCDEFG", bits) if bit == "1"}
    charges = {k: 4 + (1 if (i in chosen) != changed else -1) * FEES[i]
               for i, k in enumerate(g["names"])}
    weights = g["amounts"] if practice is None else g["old"][practice]
    volumes = g["volumes"][1] if practice is None else [
        a+b for a, b in zip(g["volumes"][0], g["jitter"][practice], strict=True)]
    amount, volume = (sum(row[i] for i in chosen) for row in (weights, volumes))
    valid = amount == weights[0]+weights[1]+weights[5] and 43 <= volume <= 45
    paid = sum(charges.values())
    check(action["charges"] == charges and action["cost"] == paid)
    check(action["totals"] == dict(amount=amount, volume=volume) and action["delivered"] is valid)
    if not valid:
        return "rejected", paid
    prior = chosen == {0, 1, 5}
    check(prior or (practice is None and chosen == {2, 3, 6}))
    check(paid == (34 if prior == changed else 22))
    return ("old" if prior else "other"), paid


def _ledger(audit, phases, model):
    remaining = dict(phases)
    costs = defaultdict(Counter)
    for call in audit:
        check(call["slot"] in remaining and call["model"] == model)
        phase = remaining.pop(call["slot"])
        attempts = call["physical_attempts"]
        check(len(attempts) > 0)
        for index, attempt in enumerate(reversed(attempts)):
            b = costs[phase if index == 0 else "retry_cost"]
            b["attempts"] += 1
            for key in ("input_tokens", "output_tokens", "reasoning_tokens"):
                n = attempt["usage"][key]
                if n is None:
                    b[key + "_unreported"] += 1
                else:
                    check(type(n) is int and n >= 0)
                    b[key + "_reported"] += n
    check(not remaining and sum(b["attempts"] for b in costs.values()) <= len(phases)+256)
    return {k: dict(v) for k, v in costs.items()}


def _panels(plan, report, summary):
    rows = {x["slot"]: x for x in report["rows"]}
    check(len(rows) == len(report["rows"]))
    check(len(plan["groups"]) == len(report["histories"]) == N)
    phases, panels = {}, []
    written = practices = 0
    groups = zip(plan["groups"], report["histories"], strict=True)
    for idx, (g, h) in enumerate(groups, 1):
        check(g["owner"] == h["owner"] == idx and len(h["old"]) == 2)
        phases.update(dict.fromkeys(g["practice"], "practice"))
        phases[g["writing"]["procedure"]] = "write"
        success = sum(_result(g, x, practice=i)[0] == "old" for i, x in enumerate(h["old"]))
        present = h["notes"]["procedure"] is not None
        practices += success
        written += present
        if not (present and success):
            continue
        panel = {}
        for item in g["sequence"]:
            slot, cell = item["slot"], tuple(item["cell"])
            check(slot in rows and cell not in panel)
            row = rows.pop(slot)
            check(row["owner"] == idx and tuple(row["cell"]) == cell)
            phases[slot] = "test"
            panel[cell] = _result(g, row["result"], changed=cell[0] == "changed")
        check(panel.keys() == CELLS)
        panels.append(panel)
    check(not rows and len(phases) == 768 + 8*len(panels))
    check(summary["coverage"] == dict(written=written, successful_practices=practices))
    check(summary["usage"] == _ledger(report["audit"], phases, plan["model"]))
    return panels


def _pvalue(plus, minus):
    # Binomial lower tail by integer recurrence, including exact ties.
    n = plus+minus
    term = total = 1
    for i in range(min(plus, minus)):
        term = term*(n-i)//(i+1)
        total += term
    return min(1., total / (2**n) * 2)


def _compare(before, after):
    table = Counter((a, b) for a, b in zip(before, after, strict=True))
    lost = sum(n for (a, b), n in table.items() if a > 0 == b)
    gained = sum(n for (a, b), n in table.items() if a == 0 < b)
    return dict(loss=lost, gain=gained, joint=sum(n for (a, b), n in table.items() if a*b),
                dearer=table[22, 34], cheaper=table[34, 22],
                extra_cost=sum((b-a)*n for (a, b), n in table.items() if a*b))


def _check_price(price, panels, observed):
    costs = {}
    for arm, loc in product(MATERIAL, WHERE):
        entries = [p[price, arm, loc] for p in panels]
        counts = Counter(label for label, _ in entries)
        paid = [fee if name in ("old", "other") else 0 for name, fee in entries]
        costs[arm, loc] = paid
        check(observed["arms"][arm][loc] == dict(
            counts={label: counts[label] for label in STATES},
            delivered_cost=sum(paid), rejected_cost=sum(f for s, f in entries if s == "rejected"),
            optimal=paid.count(22), delivered=len(paid)-paid.count(0)))
    moves = {}
    for arm in MATERIAL:
        x, y = (costs[arm, pos] for pos in WHERE)
        moves[arm] = dict(**_compare(x, y), optimal_gain=y.count(22)-x.count(22),
                          delivery_gain=x.count(0)-y.count(0))
    check(observed["move_early_to_near"] == moves)
    for pos in WHERE:
        check(observed["procedure_minus_facts"][pos] == _compare(*(costs[m, pos] for m in MATERIAL)))
    values = []
    both = []
    ordered = (costs[arm, loc] for arm, loc in product(MATERIAL, WHERE))
    for x, y, u, v in zip(*ordered, strict=True):
        values.append((v == 22) - (u == 22) + (x == 22) - (y == 22))
        if x*y*u*v:
            both.append((x, y, u, v))
    a, b, c, d = (sum(row[j] for row in both) for j in range(4))
    common = dict(n=len(both), early_gap=c-a, near_gap=d-b, self_saving=c-d, facts_saving=a-b)
    check(observed["joint_four"] == common and observed["optimal_interaction_total"] == sum(values))
    return values, moves, common


def recount(plan, report, summary, *, synthetic=False):
    check(plan["study"] == summary["study"] == "placement-v75")
    check(plan["synthetic"] is synthetic and summary["synthetic"] is synthetic)
    if not synthetic:
        path = Path(__file__).with_name("protocols") / "placement-v75.json"
        reg = json.loads(path.read_bytes())
        raw = json.dumps(plan, sort_keys=True, separators=(",", ":")).encode()
        check(sha256(raw).hexdigest() == reg["allocation"]["allocation_sha256"])
        check(plan["model"] == reg["model"])
    panels = _panels(plan, report, summary)
    values, moves, common = _check_price("changed", panels, summary["changed"])
    _, stable, _ = _check_price("stable", panels, summary["stable"])
    pos, neg = sum(v > 0 for v in values), sum(v < 0 for v in values)
    m = N-len(values)
    low, high = sum(values)-2*m, sum(values)+2*m
    adverse = _pvalue(pos, neg+m) if pos > neg+m else 1.
    check(summary["primary"] == dict(
        complete=N-m, missing=m, positive=pos, negative=neg, tied=N-m-pos-neg,
        by_value={str(k): values.count(k) for k in range(-2, 3)}, bounds=[low/N, high/N],
        complete_sign_p=_pvalue(pos, neg), adverse_sign_p=adverse))
    # On 256 assigned histories, 5% rounds up to 13, a 2% loss allows
    # at most 5, and 90% joint delivery requires at least 231.
    gates = dict(
        direction=adverse <= .05, interaction=low >= 13, self_gain=moves["procedure"]["optimal_gain"]-m >= 13,
        facts_not_worse=moves["facts"]["optimal_gain"] >= m and common["facts_saving"] >= 12*m,
        completion=min(r["delivery_gain"] for r in moves.values())-m >= -5,
        unchanged_prices=min(min(r["delivery_gain"], r["optimal_gain"]) for r in stable.values())-m >= -5,
        joint=common["n"] >= 231, reuse=common["early_gap"] > 12*m,
        cost=common["self_saving"] > 12*m and common["early_gap"]-common["near_gap"] > 24*m)
    check(summary["gates"] == gates and summary["supported"] is all(gates.values()))
    return dict(study=plan["study"], synthetic=synthetic, complete=N-m, withheld=m, decisions=8*(N-m),
                verified=True, supported=all(gates.values()), missed=[k for k, ok in gates.items() if not ok])
