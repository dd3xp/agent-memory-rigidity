"""Two exact non-memory policies on the public 17-row tasks. Never reads model decisions."""
from collections import Counter
from fractions import Fraction
import json
from pathlib import Path

from . import amount51_design as d
from .distant49_score import anchor, encode


def probabilities(spec, old):
    groups = d.amount_triples([r["amount"] for r in spec["streams"]], spec["target"])
    universe = d.jobs.options(spec, False)
    plans = d.jobs.options(spec)
    values = {r["stream"]: r["amount"] for r in spec["streams"]}

    def group(p):
        return tuple(sorted(values[n] for n in p))

    if (Counter(map(group, universe)) != groups or len(universe) != 145
            or any(universe[p] != price for p, price in plans.items())):
        raise ValueError("The two exact-amount classes are incomplete")
    output = {}
    for rule in ("uniform_rows", "uniform_classes"):
        def weight(p):
            size = len(universe) if rule == "uniform_rows" else len(groups)*groups[group(p)]
            return Fraction(1, size)
        if sum(map(weight, universe)) != 1:
            raise ValueError("Mass imbalance")
        accepted = sum(map(weight, plans))
        same = sum(weight(p) for p in plans if encode(p) == old)
        paid = sum(weight(p)*fee for p, fee in plans.items())/accepted
        output[rule] = dict(delivery=str(accepted), both=str(accepted**2),
                            old_unconditional=str(same), old_among_delivered=str(same/accepted),
                            mean_work_among_delivered=str(paid))
    return output


def evaluate(plan):
    d.allowed_slots(plan)
    table = {}
    checked = 0
    for g in plan["schedule"]:
        for layout in d.jobs.LAYOUTS:
            for w, changed in d.TASKS:
                spec = d.jobs.heldout(g, layout, w, changed, False)
                record = probabilities(spec, anchor(g))
                if table.setdefault(str(w), record) != record:
                    raise ValueError("Price, display or layout changed the control")
                checked += 1
    return dict(analytical_only=True, model_calls=0, public_variants=checked, widths=table)


if __name__ == "__main__":
    source = Path(__file__).resolve().parents[1]/"research/benchmark-results"/d.STUDY/"plan.json"
    print(json.dumps(evaluate(json.loads(source.read_bytes())), indent=2, sort_keys=True))
