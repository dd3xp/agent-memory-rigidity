"""Did an expensive missed check require an earlier literal waiver?

This post hoc check compares assigned evaluations to freely chosen practice
paths using the original within-history route identities. It neither reads
the wording for interpretation nor emits a decision-level data set.
"""

from collections import Counter
import json
from pathlib import Path

from . import advance62_score, timing61_score
from .advance62_paths import MENUS
from .inspection_timing import CHECK, Graph, STAGE, State, WAIVE
from .inspection_ledger import require
from .menu_overlap import DIRECTORY as OVERLAP, RESULTS, STUDIES


DIRECTORY = RESULTS/"identification-controls/practiced-check"
SCENES = {"v61": {"assigned-4": (0, 4), "assigned-10": (0, 10)}, "v62": MENUS}
MATCH = ("any_waiver", "same_prepayment", "same_finish", "same_path")


def signature(outcome):
    """Track both tickets, including checks before payment and uncompleted prefixes."""
    return tuple(tuple(action) for action in outcome["steps"])


def prior(old, current):
    """The supplied first step on the test is part of the state, not a voluntary action."""
    stage, waive, finish = signature(current)
    require(current["delivered"] and waive == (WAIVE, WAIVE))
    earlier = [signature(o) for o in old]
    return dict(any_waiver=any((WAIVE, WAIVE) in steps for steps in earlier),
                same_prepayment=any(steps[:2] == (stage, waive) for steps in earlier),
                same_finish=any(o["delivered"] and steps[-1] == finish
                                for o, steps in zip(old, earlier, strict=True)),
                same_path=any(o["delivered"] and steps == (stage, waive, finish)
                              for o, steps in zip(old, earlier, strict=True)))


def benefits(version, key):
    paid, loss = SCENES[version][key]
    if version == "v61":
        state = State((STAGE[paid],))
        graph = Graph(loss)
        return graph.cost_to_go(state, WAIVE) - graph.cost_to_go(state, CHECK)
    from .advance62_paths import minimum
    return minimum(key, False) - minimum(key, True)


def exposure(history):
    profiles = Counter()
    for old in history["practice"]:
        moves = signature(old)
        if (WAIVE, WAIVE) in moves:
            profiles["waive"] += 1
        elif (CHECK, CHECK) in moves:
            profiles["inspect"] += 1
        else:
            profiles["missing"] += 1
        profiles["delivered"] += old["delivered"]
    return profiles


def actions(plan, report, version, released):
    """Validate the complete original scoring first. Never filter by note content."""
    scorer = {"v61": timing61_score, "v62": advance62_score}[version]
    require(scorer.summarize(plan, report) == released and released["retained"] == 8)
    require(all(x["admitted"] for x in report["enrollment"]))
    old = {h["owner"]: h for h in report["histories"]}
    require(len(old) == len(report["histories"]) == 8)
    counts = [exposure(h) for h in old.values()]
    practice = {k: sum(r[k] for r in counts) for k in ("waive", "inspect", "delivered", "missing")}
    practice["waivers_per_history"] = [sum(r["waive"] == q for r in counts) for q in range(3)]
    practice["any_inspection"] = sum(r["inspect"] > 0 for r in counts)
    observed = {}
    for key, (paid, loss) in SCENES[version].items():
        hits = Counter({k: 0 for k in MATCH})
        joint = forward = reverse = missing = both_check = both_waive = costly = 0
        worth = benefits(version, key)
        for owner, history in old.items():
            records = [r for r in report["rows"] if r["owner"] == owner and r["start"] == "assigned"
                       and (r["cell"] == key if version == "v62" else r["lost"] == loss)]
            arms = {r["arm"]: r["outcome"] for r in records}
            require(len(records) == len(arms) == 2)
            a, b = (arms[k] for k in ("facts", "procedure"))
            complete = a["delivered"] and b["delivered"]
            joint += complete
            f, p = map(signature, (a, b))
            require(f[0] == p[0] == (STAGE[paid],)*2)
            if min(len(f), len(p)) < 2:
                missing += 1
                continue
            before, after = f[1][0], p[1][0]
            require(all(x in (CHECK, WAIVE) for x in (before, after)))
            both_check += before == after == CHECK
            both_waive += before == after == WAIVE
            reverse += before == WAIVE and after == CHECK
            if before == CHECK and after == WAIVE:
                forward += 1
                if complete and sum(a["paid"]) < sum(b["paid"]):
                    costly += 1
                    if worth > 0:
                        hits.update(prior(history["practice"], b))
        observed[key] = dict(joint=joint, benefit=worth, forward=forward, reverse=reverse,
                             both_inspect=both_check, both_waive=both_waive, missing_action=missing,
                             forward_costlier=costly, costly_misses=costly if worth > 0 else 0,
                             prior=dict(hits))
    data = dict(histories=8, practice=practice, assigned=observed)
    verify_group(version, data, released)
    return data


def verify_group(version, data, released):
    """Check public constraints. Practice linkage itself requires the sealed traces."""
    n = data["histories"]
    require(n == released["retained"] == 8)
    require(set(data) == {"histories", "practice", "assigned"})
    r = data["practice"]
    require(set(r) == {"waive", "inspect", "delivered", "missing", "waivers_per_history", "any_inspection"})
    dist = r["waivers_per_history"]
    require(len(dist) == 3 and sum(dist) == n and dist[1]+2*dist[2] == r["waive"])
    require(r["waive"] + r["inspect"] + r["missing"] == 2*n)
    require(r["delivered"] <= 2*n-r["missing"])
    require(r["any_inspection"] <= min(n-dist[2], r["inspect"]) and 2*r["any_inspection"] >= r["inspect"])
    require(all(type(x) is int and x >= 0 for x in [*dist, *(r[k] for k in r if k != "waivers_per_history")]))
    require(set(data["assigned"]) == set(SCENES[version]))
    for key, counts in data["assigned"].items():
        cell = released["cells"][key]
        pairs = cell["pairs"]
        require(set(counts) == {"joint", "benefit", "forward", "reverse", "both_inspect", "both_waive",
                                "missing_action", "forward_costlier", "costly_misses", "prior"})
        require(all(type(x) is int and (x >= 0 or k == "benefit") for k, x in counts.items() if k != "prior"))
        for k in ("forward", "reverse", "joint", "forward_costlier"):
            require(counts[k] == pairs[k])
        require(counts["missing_action"] == pairs["missing"])
        require(counts["both_waive"] + counts["both_inspect"] == pairs["other_observed"])
        if not pairs["missing"]:
            require(counts["both_inspect"] + counts["forward"] == cell["facts"]["inspect_second"])
        v = benefits(version, key)
        m = counts["costly_misses"]
        require(v == counts["benefit"] and m == (pairs["forward_costlier"] if v > 0 else 0))
        hits = counts["prior"]
        require(set(hits) == set(MATCH) and all(type(x) is int and 0 <= x <= m for x in hits.values()))
        require(max(0, m-dist[0]) <= hits["any_waiver"] <= min(m, n-dist[0]))
        require(hits["same_path"] <= hits["same_prepayment"] <= hits["any_waiver"])
        require(hits["same_path"] <= hits["same_finish"])
    return True


def check(data):
    require(set(data) == set(SCENES))
    for version, folder in zip(("v61", "v62"), STUDIES[1:], strict=True):
        verify_group(version, data[version], json.loads((RESULTS/folder/"aggregates.json").read_bytes()))
    linked = json.loads((OVERLAP/"summary.json").read_bytes())["overlap"]
    for k, margin in linked["margins"].items():
        require(margin == data["v62"]["assigned"][k]["costly_misses"])
    return True


if __name__ == "__main__":
    print(json.dumps(dict(public_constraints=check(json.loads((DIRECTORY/"counts.json").read_bytes())))))
