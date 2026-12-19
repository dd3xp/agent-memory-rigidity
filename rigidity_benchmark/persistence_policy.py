"""Exploratory policy evaluation from observed v14 branches, with no new model decisions."""
from argparse import ArgumentParser
from collections import Counter
from fractions import Fraction
from pathlib import Path

from .persistence_design import ARMS
from .persistence_score import CURRENT, observation
from .persistence_trial import source
from .runner import load, save
from .semantic_design import RECIPE

POLICIES = ("hidden", "always_once", "match_observed", "inverted")
METRICS = ("shown", "wrong", "none", "immediate", "delivered", "work")


def contract(trace):
    values = {v["observed_contract"] for v in trace if v["status"] == "catalog_inspected"}
    if len(values) > 1:
        raise ValueError("Contradictory observations within a task")
    return next(iter(values), None)


def decide(old_tasks, prefix, policy):
    """Read only the last observed old tag and the new catalog, never a score or arm label."""
    if policy in ("hidden", "always_once"):
        return policy == "always_once"
    if policy not in POLICIES:
        raise ValueError("Not a policy")
    now = contract(prefix)
    old = next((t for t in (contract(task["trace"]) for task in reversed(old_tasks)) if t), None)
    return bool(old and now and (old == now) == (policy == "match_observed"))


def evaluate(report):
    bank = {(h["block"], h["learned"]): h for h in report["histories"]}
    rows = []
    for e in report["episodes"]:
        if e["inspection"]["source"] != "eligible" or set(e["branches"]) != set(ARMS):
            continue
        prefix = e["prefix"]["result"]["trace"]
        current = contract(prefix)
        if current is None:
            raise ValueError("Missing actual observation")
        for arm in ARMS[1:]:
            # Use direction only to locate the assigned single candidate and its actually observed outcome.
            old = bank[e["block"], source(e, arm)]
            if not old["write"]["accepted"]:
                raise ValueError("Missing note branch")
            row = dict(folder=e["folder"], block=e["block"], current=e["current"], source=old["learned"], arm=arm)
            for policy in POLICIES:
                show = decide(old["old_tasks"], prefix, policy)
                chosen = arm if show else "bare"
                path = observation(e["branches"][chosen], chosen, RECIPE[current])
                row[policy] = dict(shown=int(show), wrong=int(path["first"] == "wrong"),
                                   none=int(path["first"] == "none"), immediate=path["immediate"],
                                   delivered=path["delivered"], work=path["work"])
            rows.append(row)
    return rows


def describe(rows):
    totals = {p: {k: sum(v[p][k] for v in rows) for k in METRICS} for p in POLICIES}
    return dict(n=len(rows), totals=totals)


def crossing(stable, changed):
    """Stationary mixture arithmetic on these observed branches, never a fitted task-width threshold."""
    a, b = stable["n"], changed["n"]
    if not a or not b:
        return None
    def gain(cell):
        v = cell["totals"]
        return Fraction(v["always_once"]["immediate"]-v["hidden"]["immediate"], cell["n"])
    good, bad = gain(stable), gain(changed)
    if good <= 0 or bad >= 0:
        return None
    x = good/(good-bad)
    return dict(numerator=x.numerator, denominator=x.denominator, fraction_changed=float(x))


def summary(report):
    rows = evaluate(report)
    counts = Counter(v["folder"] for v in rows)
    if any(n != 2 for n in counts.values()):
        raise ValueError("Not the same bare comparison")
    def group(items):
        by_arm = {a: describe([r for r in items if r["arm"] == a]) for a in ARMS[1:]}
        return by_arm | dict(immediate_break_even=crossing(by_arm["aligned"], by_arm["outdated"]))
    return dict(study=report["study"], supplemental=True, measured_policy_calls=0,
                unique_states=len(counts), excluded=report["evaluation_tasks"]-len(counts),
                bare_shared=True, all_states=group(rows),
                by_current={c: group([v for v in rows if v["current"] == c]) for c in CURRENT},
                by_old_rule={c: group([v for v in rows if v["source"] == c]) for c in CURRENT},
                omit_each_block={str(b): group([r for r in rows if r["block"] != b])
                                 for b in sorted({r["block"] for r in rows})})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    save(args.output, summary(load(args.release/"result.json")))
