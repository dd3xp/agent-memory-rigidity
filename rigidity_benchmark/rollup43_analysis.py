"""Paired results and acceptance accounting for the registered nested roll-up tasks."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import csv
from pathlib import Path

from .analysis import usage_summary
from .rollup_accounting import ABSENT, FIELDS, compare
from .rollup43_design import LEDGERS, LEVELS, SOURCE, allowed_slots, blocks, internal, ledger
from .rollup43_public import restore
from .rollup43_score import summarize
from .runner import load, save


ARMS = ("note", "off")
LABELS = ("retained_valid", "obsolete", "nearest_repair", "other_valid", "other_wrong", "absent")


def costs(plan, calls):
    allowed, groups = allowed_slots(plan), defaultdict(list)
    for c in calls:
        x = allowed[c["slot"]]
        if x["phase"] == "evaluation":
            name = ("changed_" if x["changed"] else "stable_") + x["arm"]
        else:
            name = "write" if x["stage"] == "write" else "old"
        groups["all"].append(c)
        groups[name].append(c)
    result = {}
    for name, items in groups.items():
        failed = [dict(c, physical_attempts=c["physical_attempts"][:-1]) for c in items
                  if len(c["physical_attempts"]) > 1]
        result[name] = dict(usage=usage_summary(items)[SOURCE],
                            reported_high=sum(c["reported_effort"] == "high" for c in items),
                            retry_attempts_only=usage_summary(failed).get(SOURCE))
    return result


def count(pairs):
    out = dict(pairs=len(pairs), losses=sum(x["delta"] < 0 for x in pairs),
               rescues=sum(x["delta"] > 0 for x in pairs),
               both_wrong=sum(not x["note"]["delivered"] and not x["off"]["delivered"] for x in pairs),
               different_plan=sum(x["note"]["plan"] != x["off"]["plan"] for x in pairs),
               obsolete_on_loss=sum(x["note"]["label"] == "obsolete" and x["delta"] < 0 for x in pairs),
               delivery_delta=sum(x["delta"] for x in pairs))
    for arm in ARMS:
        labels = Counter(x[arm]["label"] for x in pairs)
        out[arm] = dict(delivered=sum(x[arm]["delivered"] for x in pairs),
                        operations=7*(len(pairs)-labels["absent"]),
                        **{label: labels[label] for label in LABELS})
    out["obsolete_delta"] = out["note"]["obsolete"]-out["off"]["obsolete"]
    return out


def accounting(plan, index, owners):
    """Apply the registered substitutions within owner before pooling."""
    pool, detail, totals = blocks(), [], []
    for g in plan["schedule"]:
        who = g["owner"]
        if who not in owners:
            continue
        block = pool[who-1]
        for changed in (False, True):
            for high in (2, 3, 4):
                choices = {}
                for kind in LEDGERS:
                    choices[kind] = {}
                    for arm in ARMS:
                        products = [index[who, kind, changed, t][arm]["plan"] for t in (1, high)]
                        choices[kind][arm] = tuple(internal(x, g["names"]) if x else ABSENT for x in products)
                target = ledger(block, g, item=dict(ledger="flat", changed=changed, width=1))["target"]
                values = compare(block["cells"], target, 1, high, choices)
                for kind in LEDGERS:
                    for arm in ARMS:
                        for t, col in ((1, "narrow"), (high, "wide")):
                            if values[kind][arm][col] != index[who, kind, changed, t][arm]["delivered"]:
                                raise ValueError("Counterfactual ledger changed the actual outcome")
                detail.append(dict(owner=who, changed=changed, width=high, values=values))
    for changed in (False, True):
        for high in (2, 3, 4):
            items = [d["values"] for d in detail if d["changed"] == changed and d["width"] == high]
            for kind in (*LEDGERS, "growing_minus_flat"):
                for name in ((*ARMS, "note_minus_off") if kind in LEDGERS else ("note_minus_off",)):
                    rows = [d[kind][name] if kind in LEDGERS else d[kind] for d in items]
                    sums = {k: sum(r[k] for r in rows) for k in FIELDS}
                    if sums["credit_twice"] + sums["choice_twice"] != 2*sums["net"]:
                        raise ValueError("Counterfactual decomposition failed")
                    switches = sum(r["product_changed"] for r in rows) if name in ARMS else None
                    totals.append(dict(changed=changed, width=high, ledger=kind, arm=name,
                                       histories=len(rows), switches=switches, **sums))
    return dict(totals=totals, individual=detail)


def analyze(plan, report, receipts):
    score = summarize(plan, report)
    pairs = score["pairs"]
    owners = [h["owner"] for h in report["enrollment"] if h["admitted"]]
    index = {(r["owner"], r["ledger"], r["changed"], r["width"]): r for r in pairs}
    if len(index) != 16*len(owners):
        raise ValueError("Incomplete or duplicate cells")
    stable, changed = ([x for x in pairs if x["changed"] == flag] for flag in (False, True))
    cells = [dict(ledger=kind, width=t, changed=flag, **count(
        [index[o, kind, flag, t] for o in owners]))
        for flag in (False, True) for kind in LEDGERS for t in LEVELS]
    gains = [x for x in stable if x["delta"] > 0]
    cross = [index[x["owner"], x["ledger"], True, x["width"]] for x in gains]
    summary = dict(registered=score["registered"], enrollment=report["enrollment"],
                   stable=count(stable), changed=count(changed), by_condition=cells,
                   by_history=[dict(owner=o, changed=flag, **count(
                       [x for x in pairs if x["owner"] == o and x["changed"] == flag]))
                       for o in owners for flag in (False, True)],
                   omit_one=[dict(excluding=o, changed=count([x for x in changed if x["owner"] != o]),
                                  stable=count([x for x in stable if x["owner"] != o])) for o in owners],
                   changed_given_stable_rescue=count(cross), costs=costs(plan, receipts))
    return summary, pairs, accounting(plan, index, owners)


def table(path, rows, keys):
    with path.open("x", encoding="utf-8", newline="") as stream:
        out = csv.DictWriter(stream, fieldnames=keys, lineterminator="\n")
        out.writeheader()
        out.writerows(rows)


def derive(source, output):
    plan = load(source/"plan.json")
    calls = load(source/"model-decisions.json")
    report = restore(plan, load(source/"actions.json"), calls)
    stats, pairs, bridges = analyze(plan, report, calls)
    save(output/"summary.json", stats)
    save(output/"accounting.json", bridges)
    public = []
    for row in pairs:
        result = {k: v for k, v in row.items() if k not in ARMS}
        for arm in ARMS:
            result.update({arm+"_"+k: v for k, v in row[arm].items()})
        public.append(result)
    fields = ["owner", "scene", "ledger", "changed", "width", "previous", "closest", "delta", "primary"]
    fields.extend(a+"_"+k for a in ARMS for k in ("slot", "plan", "delivered", "label"))
    table(output/"pairs.csv", public, fields)
    table(output/"substitutions.csv", bridges["totals"], list(bridges["totals"][0]))


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    opts = parser.parse_args()
    derive(opts.source, opts.output)
