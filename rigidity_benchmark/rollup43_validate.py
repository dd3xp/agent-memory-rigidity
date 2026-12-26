"""Independent checks from seven-column sums, without the release engine or primary scorer."""
from argparse import ArgumentParser
from collections import Counter
from itertools import product
from pathlib import Path

from .runner import load, save


def accepted(record, target, tolerance, volume):
    def total(row, bits):
        return sum(x for x, b in zip(row, bits, strict=True) if b == "1")
    return {"".join(bits) for bits in product("01", repeat=7)
            if total(record["amounts"], bits) == target and abs(total(record[volume], bits)-14) <= tolerance}


def distribution(signs):
    """Accumulate sign flips without using the scorer's binomial tail."""
    if not signs:
        return None
    ways = Counter({0: 1})
    for v in signs:
        if v:
            update = Counter()
            for s, n in ways.items():
                update[s-v] += n
                update[s+v] += n
            ways = update
    total = sum(signs)
    tail = sum(n for s, n in ways.items() if abs(s) >= abs(total))
    return dict(scenes=len(signs), positive=signs.count(1), negative=signs.count(-1), zero=signs.count(0),
                net=total, rate=total/len(signs), support=ways.total(), extreme=tail, two_sided_p=tail/ways.total())


def check(folder):
    plan = load(folder/"plan.json")
    inputs = load(folder/"actions.json")
    summary = load(folder/"analysis/summary.json")
    counter = load(folder/"analysis/accounting.json")
    controls = Path(__file__).resolve().parents[1]/"research/benchmark-results/identification-controls"
    blocks = load(controls/"rollup-tolerance/control.json")["blocks"]
    actions = {r["slot"]: r["plan"] for r in inputs["decisions"]}
    if len(actions) != len(inputs["decisions"]):
        raise ValueError("Duplicated held-out action")
    scores, signs, cross, adm = Counter(), [], {}, []
    solves = 0
    for g, h in zip(plan["schedule"], inputs["learning"], strict=True):
        who = g["owner"]
        block = blocks[who-1]
        lower = 33 if g["mirrored"] else 20
        upper = 31 if g["mirrored"] else 22

        def abstract(p):
            if p is None:
                return None
            return "".join(dict(zip("ABCDEFG", p, strict=True))[k] for k in g["names"])

        old = [accepted(r, lower, 4, "volumes") for r in block["old"]]
        if len(old[0]) != 1 or old[0] != old[1]:
            raise ValueError("Undefined earlier solution")
        previous, = old[0]
        successes = sum(abstract(a["plan"]) == previous for a in h["old"])
        valid = h["valid_note"]
        adm.append(dict(owner=who, wins=successes, valid_note=valid, admitted=bool(successes and valid)))
        if not successes or not valid:
            continue
        solutions, picks = {}, {}
        for item in g["sequence"]:
            t, changed, kind, arm = (item[k] for k in ("width", "changed", "ledger", "arm"))
            key = changed, kind, t
            if key not in solutions:
                targets = accepted(block["ledgers"], upper if changed else lower, t, kind)
                if len(targets) != (t if kind == "growing" else 1) or ((previous in targets) == changed):
                    raise ValueError("Feasibility violation")
                if changed and sum(sum(a != b for a, b in zip(p, previous)) == 1 for p in targets) != 1:
                    raise ValueError("Missing unique one-edit repair")
                solutions[key] = targets
                solves += 1
            picks[key, arm] = abstract(actions.pop(item["slot"]))
        for key, answers in solutions.items():
            change, kind, t = key
            note, off = (picks[key, arm] for arm in ("note", "off"))
            if change:
                signs.append(int(note == previous) - int(off == previous))
            scores[change, "note"] += note in answers
            scores[change, "off"] += off in answers
            if t > 1:
                small = change, kind, 1
                for arm in ("note", "off"):
                    x, y = picks[small, arm], picks[key, arm]
                    n = solutions[small]
                    a, b, c, d = x in n, x in answers, y in n, y in answers
                    cross[who, change, kind, t, arm] = (int(a), int(b), int(c), int(d))
    if actions or adm != summary["enrollment"] or distribution(signs) != summary["registered"]:
        raise ValueError("Acquisition or registered outcome disagrees")
    for change, label in ((False, "stable"), (True, "changed")):
        for arm in ("note", "off"):
            if summary[label][arm]["delivered"] != scores[change, arm]:
                raise ValueError("Wrong delivery count")
    n_checks = len(cross)
    for entry in counter["individual"]:
        for kind in ("growing", "flat"):
            for arm in ("note", "off"):
                v = entry["values"][kind][arm]
                actual = tuple(v[k] for k in ("narrow", "early_under_wide", "late_under_narrow", "wide"))
                key = entry["owner"], entry["changed"], kind, entry["width"], arm
                if cross.pop(key) != actual:
                    raise ValueError("Rescoring disagrees")
    if cross:
        raise ValueError("Incomplete rescoring")
    return dict(verified=True, model_calls=0, old_jobs=2*len(adm), changed_pairs=len(signs),
                held_out_cells=solves, independently_enumerated_plans=128*(solves+2*len(adm)),
                verified_substitutions=n_checks, randomization=distribution(signs))


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, check(args.source))
