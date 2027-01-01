"""Recount three lost practices, two skipped practices, and all assigned v75 octets."""
from hashlib import sha256
import json
from pathlib import Path

from research.check_placement75 import CELLS, N, _check_price, _ledger, _pvalue, _result, check


def _panels(plan, report, summary):
    rows = {x["slot"]: x for x in report["rows"]}
    check(len(rows) == len(report["rows"]))
    check(len(plan["groups"]) == len(report["histories"]) == N)
    phases, panels = {}, []
    written = practices = 0
    audit = report["audit"]
    check(len(audit) >= 763)
    check([a["slot"] for a in audit[:763]] ==
          [f"formal-{n:04}" for n in range(1, 769) if n not in (210, 512, 513, 515, 516)])
    unknown = [a for a in audit if a["status"] == "delivery_unknown"]
    check(unknown == [audit[208], audit[509], audit[510]])
    for loss, reason in zip(unknown, ("TimeoutError", "RemoteDisconnected", "URLError"), strict=True):
        check(loss["response_id"] is None and len(loss["physical_attempts"]) == 1)
        attempt, = loss["physical_attempts"]
        check(attempt["status"] == reason and all(x is None for x in attempt["usage"].values()))
    groups = zip(plan["groups"], report["histories"], strict=True)
    for idx, (g, h) in enumerate(groups, 1):
        check(g["owner"] == h["owner"] == idx)
        if idx == 171:
            check(g["practice"] == ["formal-0511", "formal-0512"] and g["writing"]["procedure"] == "formal-0513")
            check(h["missing_practice"] == "formal-0511" and h["writing"] == "withheld" and not h["old"])
            phases["formal-0511"] = "practice"
            continue
        if idx == 172:
            check(g["practice"] == ["formal-0514", "formal-0515"] and g["writing"]["procedure"] == "formal-0516")
            check(h["missing_practice"] == "formal-0514" and h["writing"] == "withheld" and not h["old"])
            phases["formal-0514"] = "practice"
            continue
        phases.update(dict.fromkeys(g["practice"], "practice"))
        if idx == 70:
            check(g["practice"] == ["formal-0208", "formal-0209"] and g["writing"]["procedure"] == "formal-0210")
            check(h["missing_practice"] == "formal-0209" and h["writing"] == "withheld" and len(h["old"]) == 1)
            practices += int(_result(g, h["old"][0], practice=0)[0] == "old")
            continue
        check(len(h["old"]) == 2)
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
    check(not rows and len(phases) == 763 + 8*len(panels))
    check(summary["coverage"] == dict(written=written, successful_practices=practices,
                                      unknown_practices=3, withheld_writes=3, withheld_practices=2))
    check(summary["usage"] == _ledger(report["audit"], phases, plan["model"]))
    return panels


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
