"""Exhaustive sensitivity check on alternative second steps, using only public v57 tables."""

from collections import Counter
from itertools import combinations, product
import json
from pathlib import Path
import runpy


SOURCE = Path(__file__).resolve().parents[2] / "release-v57-relay-methods"
CELLS = tuple(product((8, 16), (3, 5)))
ARMS = ("procedure", "facts")
BOXES = frozenset("ABCDEFGHIJKL")


def geometry(plan):
    """The best route must be unique. Check goal direction and enumerate matched alternatives."""
    counts, neighbors = Counter(), Counter()
    for group in plan["schedule"]:
        old = set(group["old"])
        first, practice = group["practice"]
        prior = set(first["initial"]) ^ old ^ set(first["target"])
        assert prior == set(practice["initial"]) ^ old ^ set(practice["target"])
        assert len(prior) == 2
        seen = set()
        for job in group["sequence"]:
            if job["position"] or job["entries"] != 20:
                continue
            flag = job["changed"]
            key = job["methods"], job["better"], flag
            assert key not in seen
            seen.add(key)
            origin, goal = map(set, (job["initial"], job["target"]))
            assert origin | goal <= BOXES and len(goal) == 6
            routes = {k: set(v) for k, v in job["routes"].items()}
            assert len(routes) == 20 and all(v <= BOXES and len(v) == 6 for v in routes.values())
            assert all(len(v ^ old) == 6 for v in routes.values() if v != old)
            charges = {k: len(origin ^ v ^ goal) for k, v in routes.items()}
            assert min(charges.values()) == 2
            best, = [k for k, units in charges.items() if units == 2]
            assert practice["routes"][best] == job["routes"][best]
            mid = origin ^ routes[best]
            fix = mid ^ goal
            assert (routes[best] == old) == (not flag)
            assert len(fix & prior) == 2-int(flag)
            counts[flag, len(mid-goal), len(goal-mid)] += 1
            if flag:
                continue
            # Keep the old intermediate state. Replace one of the two boxes
            # to be moved without changing the number moved per direction.
            options = []
            for pair in combinations(sorted(BOXES), 2):
                candidate = set(pair)
                if len(candidate & fix) != 1 or len(candidate & mid) != len(fix & mid):
                    continue
                target = mid ^ candidate
                assert len(target) == len(goal) and len(target ^ goal) == 2
                assert all(len(origin ^ move ^ target) >= 4 for move in routes.values() if move != old)
                options.append(pair)
            neighbors[len(mid), len(options)] += 1
        assert seen == {(m, k, c) for m, k in CELLS for c in (False, True)}
    return dict(
        movements=[dict(changed=c, right_to_left=a, left_to_right=b, orders=v)
                   for (c, a, b), v in sorted(counts.items())],
        matched_targets=[dict(intermediate_right=n, alternative_targets=k, orders=v)
                         for (n, k), v in sorted(neighbors.items())],
    )


def complete(counts, changed):
    """Keep observed optimal-branch results and vary every unobserved one separately."""
    panel = {(r["methods"], r["layout"]): r for r in counts["cells"]
             if r["entries"] == 20 and r["changed"] == changed}
    assert set(panel) == set(CELLS)
    fixed, gaps = {}, []
    for key in CELLS:
        cell = panel[key]
        for arm in ARMS:
            x = cell[arm]
            assert x["valid"] == cell["n"] == 3
            assert 0 <= x["optimal"] <= x["best_route"] <= 3
            fixed[key, arm] = x["optimal"]
            gaps.extend([(key, arm)] * (3 - x["best_route"]))
    assert len(gaps) == (3 if changed else 0)
    rows = []
    for choice in product((0, 1), repeat=len(gaps)):
        filled = fixed.copy()
        for index, result in zip(gaps, choice, strict=True):
            filled[index] += result
        totals = [sum(filled[k, arm] for k in CELLS) for arm in ARMS]
        a, b, c, d = [filled[k, "procedure"] - filled[k, "facts"] for k in CELLS]
        rows.append(dict(procedure=totals[0], facts=totals[1], difference=totals[0]-totals[1],
                         methods=c+d-a-b, cheaper=b+d-a-c))
    return dict(missing_by_arm={a: sum(t == a for _, t in gaps) for a in ARMS},
                total_denominator=12, contrast_denominator=6, completions=rows)


def assess():
    def load(name):
        return json.loads((SOURCE / name).read_bytes())

    data = load("aggregates.json")
    assert runpy.run_path(str(SOURCE / "check_tables.py"))["verify"](data)["histories"] == 3
    stable, changed = [complete(data, c) for c in (False, True)]
    baseline, = stable["completions"]
    paired = sorted({r["difference"] - baseline["difference"] for r in changed["completions"]})
    return dict(model_calls=0, post_hoc=True, geometry=geometry(load("plan.json")),
                stable=stable, changed=changed, changed_minus_stable=paired)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    result = assess()
    assert result == json.loads(Path(__file__).with_name("bounds.json").read_bytes())
    print("Grouped branch bounds and synthetic geometry reproduced.")
