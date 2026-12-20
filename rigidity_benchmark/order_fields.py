"""Identification of signed, registered totals in the v26 to v33 releases.

For a final computation with an executed publish, replace only its two
operands. Keep every other command. A candidate must reproduce the full
observed graph except the field identifying that final order and its copy.
No claim about how likely the model is to choose any compatible variant.
"""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from copy import deepcopy
from fractions import Fraction
from math import isclose
from pathlib import Path

from .diversity_state import sites
from .rebuild_state import EmptyGraph
from .reuse29_design import world_of
from .runner import load, save
from .selective_graph import Graph
from .selective_reuse_control import ReuseGraph
from .split_control import edit_mask
from .split_release import PAIRS


RELEASES = ("diversity", "crossed", "competing", "selective-reuse", "receipt-conflict",
            "receipt-visibility", "competing-visibility", "facts-workflow")
COUNTS = (256, 192, 160, 192, 144, 192, 192, 128)
XOR = {"neither": 0, "east": 2, "west": 1, "both": 3}
# Fix the label of relative product 0 to zero. Complement gives the same split.
CODES = ("none", *(f"0{i:03b}" for i in range(1, 8)), "full")


def swaps(deltas):
    """Exact two-sided sign swaps, including two-unit changes."""
    counts = Counter({0: 1})
    for d in deltas:
        after = Counter()
        for k, n in counts.items():
            after[k-d] += n
            after[k+d] += n
        counts = after
    threshold = abs(sum(deltas))
    return Fraction(sum(n for k, n in counts.items() if abs(k) >= threshold), 2**len(deltas))


def graph_of(v, plan, group, r):
    if v == 26:
        src = plan["acquisition"][group["owner"]-1]
        old = tuple(src["lesson"]["orders"])
        return (EmptyGraph(sites(src["menu_seed"], r["width"], r["rotation"]), old, r["goal"]),
                PAIRS.index(old) ^ XOR[r["goal"]])
    menu = sites((group if v <= 29 else r)["menu_seed"], r["width"], r["rotation"])
    if v in (27, 28):
        old = PAIRS[r["stale" if v == 27 else "reference"]]
        graph = EmptyGraph(menu, old, r["goal"])
    elif v == 29:
        graph = ReuseGraph(menu, world_of(group["owner"], r))
    else:
        old = PAIRS[r["incumbent"]]
        graph = Graph(menu, old, edit_mask(old, PAIRS[r["target"]]))
    return graph, r["target"]


def coarse(outcome):
    data = deepcopy(outcome)
    data.pop("submitted", None)
    calc, pub = data["path"][-2:]
    if calc["status"] != "materialized" or pub["action"] != "publish":
        raise ValueError("No materialized order at publication")
    del calc["edit"]
    return data


def possibilities(graph, target, action, released):
    commands = action["commands"]
    original = graph.evaluate(action["terminal"], commands)
    if original != released:
        raise ValueError("Graph reconstruction mismatch")
    path = original["path"]
    if len(path) < 2 or path[-1]["action"] != "publish" or path[-2]["status"] != "materialized":
        return None, [None]
    if len(commands) != len(path) or commands[-1] != "publish":
        raise ValueError("Unexecuted command at publication")
    method, *args = commands[-2].split()
    real = PAIRS.index(tuple(args)) ^ target
    observed = coarse(original)
    feasible = []
    for n, order in enumerate(PAIRS):
        batch = commands[:-2] + [" ".join((method, *order)), "publish"]
        if coarse(graph.evaluate("execute", batch)) == observed:
            feasible.append(n ^ target)
    if real not in feasible:
        raise ValueError("Original command is not feasible")
    return real, sorted(feasible)


def term(v, owner, r):
    """Return a randomization unit and signed weight by target-relative order.

    The seven order-specific contrasts count only executed rebuilds.
    v29 uses a separate joint rule below.
    """
    w, arm = r["width"], r["arm"]
    if v == 26:
        if r["goal"] != "neither":
            return (owner, w, r["goal"]), {XOR[r["goal"]]: {"note": 1, "facts": -1}[arm]}
    elif v == 27:
        if arm != "none":
            weight = {"stale": 1, "matched": -1}[arm]
            return (owner, w, r["target"]), {r["stale"] ^ r["target"]: weight}
    elif v == 28:
        if arm in ("east", "west"):
            sign = 1 if arm == "east" else -1
            return (owner, w, r["target"]), {2: sign, 1: -sign}
    elif v == 30:
        if arm != "off":
            j = r["incumbent"] ^ 3 ^ r["target"]
            return (owner, w, r["scene"], r["incumbent"]), {j: {"contrary": 1, "aligned": -1}[arm]}
    elif v == 31:
        if arm == "off":
            weight = 1 if r["visible"] else -1
            return (owner, w, r["scene"], r["side"]), {r["incumbent"] ^ r["target"]: weight}
    elif v == 32:
        if arm != "current":
            j = r["incumbent"] ^ 3 ^ r["target"]
            sign = (1 if not r["visible"] else -1) * {"off": -1, "stale": 1}[arm]
            return (owner, w, r["scene"], r["side"]), {j: sign}
    elif v == 33 and arm == "stale":
        j = r["incumbent"] ^ 3 ^ r["target"]
        return (owner, w, r["scene"], r["side"]), {j: 1 if r["augmented"] else -1}
    return None


def supported(real, feasible, weights, code):
    if real is None:
        return {0}
    if real not in feasible or code not in CODES:
        raise ValueError("Missing realized order or unknown field code")
    if code == "full":
        return {weights.get(real, 0)}
    return {weights.get(x, 0) for x in feasible if code == "none" or code[x] == code[real]}


def combine(parts):
    values = {0}
    for part in parts:
        values = {a+b for a in values for b in part}
    return sorted(values)


def joint(rows):
    # The two worlds have to succeed at their respective minimum work in the same arm.
    def hit(arm):
        return int(rows[arm, "tolerated"] and rows[arm, "critical"])
    return hit("facts") - hit("note")


def analyze(folder, v):
    plan = load(folder/"plan.json")
    actions = load(folder/"actions.json")
    paths = load(folder/"analysis/paths.json")
    registered = load(folder/"analysis/scores.json")["registered"]
    if plan["study"] != folder.name or actions["study"] != folder.name:
        raise ValueError("Wrong release")
    stream = []
    qualified = {a["owner"] for a in actions["enrolled"] if a["staged"]}
    for group in plan["schedule"]:
        # Panel 1 in v30 failed the historical qualification before testing.
        if v == 30 and not set(group["sources"]) <= qualified:
            continue
        stream.extend((group, row) for row in group["sequence"])
    if len(paths) != COUNTS[v-26] or {r["slot"] for _, r in stream} != set(paths):
        raise ValueError("Enrolled slots changed")
    units, reuse, witnesses = defaultdict(list), defaultdict(dict), []
    for (group, row), a in zip(stream, actions["decisions"], strict=True):
        if a["slot"] != row["slot"]:
            raise ValueError("Mismatched action stream")
        graph, target = graph_of(v, plan, group, row)
        out = paths[row["slot"]]
        real, options = possibilities(graph, target, a, out)
        graph.distance.cache_clear()
        owner = group["owner"]
        if real is not None:
            witnesses.append(dict(slot=row["slot"], observed=real, feasible=options))
        if v == 29:
            if row["kind"] in ("tolerated", "critical"):
                price = 0 if row["kind"] == "tolerated" else 12288
                reuse[owner, row["width"]][row["arm"], row["kind"]] = out["delivered"] and out["work"] == price
            continue
        definition = term(v, owner, row)
        if definition is not None:
            key, weights = definition
            units[key].append({c: supported(real, options, weights, c) for c in CODES})
    for key, flags in reuse.items():
        if len(flags) != 4:
            raise ValueError("Incomplete joint endpoint")
        units[key].append({c: {joint(flags)} for c in CODES})
    expected = {29: 1, 32: 4}.get(v, 2)
    if not units or any(len(rows) != expected for rows in units.values()):
        raise ValueError("Incomplete primary contrast")

    def score(rows):
        return sum(next(iter(row["full"])) for row in rows)

    deltas = [score(rows) for rows in units.values()]
    p = swaps(deltas)
    net = sum(deltas)
    recorded = registered["repeat_net" if v == 31 else "excess_j" if v == 33 else "net"]
    n = registered["pairs" if v == 31 else "units" if v == 32 else "n"]
    if net != recorded or len(deltas) != n or not isclose(float(p), registered["two_sided_p"], rel_tol=1e-12):
        raise ValueError("Independent primary reconstruction mismatch")
    support = {c: combine(row[c] for rows in units.values() for row in rows) for c in CODES}
    if support["full"] != [net] or any(net not in allowed for allowed in support.values()):
        raise ValueError("Invalid completion")
    if Counter(key[1] for key in units) != {w: n//4 for w in range(1, 5)}:
        raise ValueError("Missing or unbalanced method width")
    width = {str(w): sum(score(x) for key, x in units.items() if key[1] == w) for w in range(1, 5)}
    return dict(study=folder.name, decisions=len(stream), units=n, net=net,
                denominator=n * (2 if v == 28 else 1), two_sided_p=str(p), net_by_width=width,
                support=support, final_rebuilds=len(witnesses), witnesses=witnesses)


def synthesize(root):
    studies = {str(v): analyze(root/f"release-v{v}-{name}", v)
               for v, name in enumerate(RELEASES, 26)}
    resolved = {c: [int(v) for v, r in studies.items() if len(r["support"][c]) == 1] for c in CODES}
    return dict(model_calls=0, post_hoc=True, resolved=resolved, studies=studies)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, synthesize(args.root))
