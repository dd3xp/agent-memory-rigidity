"""Negative control for interpreting a submitted product as workflow reuse.

Only public actions with a visible failed recipe are eligible. The rewriter
itself gets neither the contract nor the previous history. Each side is fixed
for the entire corpus and both results are reported.
"""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from . import compvis32_design, compvis32_public, conflict30_design, conflict30_public
from . import mirror39_design, mirror39_public, visibility31_design, visibility31_public
from .mirror_correction import stage
from .receipt_conflict_control import classify, files, physical, products, staged
from .runner import load, save
from .selective_graph import Graph, METHODS, redact
from .split_control import edit_mask
from .split_release import PAIRS

STUDIES = (
    (conflict30_design, conflict30_public),
    (visibility31_design, visibility31_public),
    (compvis32_design, compvis32_public),
    (mirror39_design, mirror39_public),
)
SIDES = {"east": 2, "west": 1}
SOURCES = ("plan.json", "actions.json", "model-decisions.json",
           "analysis/paths.json", "analysis/scores.json")


def rewrite(commands, visible, side):
    """Before execution, edit only a planned final re-creation of the known rejection."""
    if side not in SIDES or commands != redact(commands):
        raise ValueError("Use one fixed side and finite commands")
    if visible is None or not commands or len(commands) < 2 or commands[-1] != "publish":
        return commands
    if type(visible) is not int or visible not in range(4):
        raise ValueError("Unknown recipe")
    method, *args = commands[-2].split()
    if method not in METHODS or tuple(args) != PAIRS[visible]:
        return commands
    corrected = " ".join((method, *PAIRS[visible ^ SIDES[side]]))
    return commands[:-2] + [corrected, "publish"]


def identity(route, i, t):
    return {"target": t, "direct": i, "repeat": i, "opposite": i ^ 3,
            "both_wrong": t ^ 3, "absent": None}[route]


def witness(task, layout, labels, row):
    """Verify every executed action on physical files and the graph independently."""
    commands = row["commands"]
    receipt = row["outcome"]
    i, t = row["incumbent"], row["target"]
    if not row.get("visible", True) or task.check() != "mismatch" or i ^ t not in (1, 2):
        raise ValueError("Expected a visible rejection and one incorrect field")
    # Decide variants before consulting the observed outcome.
    variants = {side: rewrite(commands, i, side) for side in SIDES}
    graph = Graph(layout, PAIRS[i], edit_mask(PAIRS[i], PAIRS[t]))
    try:
        route = classify(receipt, i, t)
        work = receipt["work"]
        if commands is not None and physical(task, graph, commands, labels, i, t) != (route, work):
            raise ValueError("Observed product disagrees with the physical copy")
        before = identity(route, i, t)
        after = {}
        for side, edited in variants.items():
            if edited == commands:
                if route == "repeat":
                    raise ValueError("Unrecognized paid repetition")
                after[side] = before
                continue
            # A syntactically repeated order following a failed prefix would not execute.
            if (edited[:-2] != commands[:-2] or edited[-1] != commands[-1]
                    or edited[-2].split()[0] != commands[-2].split()[0]):
                raise ValueError("Counterfactual changed the path")
            tag, cost = physical(task, graph, edited, labels, i, t)
            current = graph.evaluate("execute", edited)
            def charge_path(result):
                return [(e["action"], e["cost"], e.get("site")) for e in result["path"]]
            if cost != work or charge_path(current) != charge_path(receipt):
                raise ValueError("Non-comparable work, method, site or step count")
            after[side] = identity(tag, i, t)
            if route == "absent":
                if tag != "absent" or current != receipt:
                    raise ValueError("Editing a failed command unexpectedly changed the trajectory")
            elif route != "repeat" or after[side] != i ^ SIDES[side]:
                raise ValueError("Unexpected final order")
        if route == "repeat" and set(after.values()) != {t, t ^ 3}:
            raise ValueError("The two corrections must have opposite outcomes")
        return dict(slot=row["slot"], arm=row["arm"], width=row["width"], incumbent=i,
                    target=t, route=route, work=work, actual=before,
                    blocked_edit=route == "absent" and variants["east"] != commands, **after)
    finally:
        graph.distance.cache_clear()


def _outcomes(rows, field):
    return dict(delivered=sum(r[field] == r["target"] for r in rows),
                other_goal=sum(r[field] == r["target"] ^ 3 for r in rows),
                writer_matches=(sum(r[field] == r["writer_goal"] for r in rows)
                                if all(r["writer_goal"] is not None for r in rows) else None))


def aggregate(rows):
    repeated = [r for r in rows if r["route"] == "repeat"]
    results = {k: _outcomes(rows, k) for k in ("actual", "east", "west")}
    for k in ("delivered", "other_goal"):
        if (sum(results[s][k] for s in SIDES) - 2*results["actual"][k]) != len(repeated):
            raise ValueError("Directional accounting mismatch")
    return dict(n=len(rows), blocked_edits=sum(r["blocked_edit"] for r in rows),
                duplicate_rebuilds=len(repeated), direct=sum(r["route"] == "direct" for r in rows),
                total_work=sum(r["work"] for r in rows), duplicate_work=sum(r["work"] for r in repeated),
                writer_relation_to_failure=Counter(
                    {x: sum(r["writer_goal"] is not None and (r["writer_goal"] ^ r["incumbent"]) == x
                            for r in rows) for x in range(4)}), **results)


def contrast(entries):
    """Count paired control-to-writer matches under the SAME repair on both sides."""
    if {r["arm"] for r in entries} != {"off", "current", "stale"}:
        raise ValueError("Only for the three compatible workflow conditions")
    pairs = defaultdict(dict)
    for r in entries:
        key = r["panel"], r["width"], r["incumbent"], r["target"]
        if r["arm"] in pairs[key]:
            raise ValueError("Duplicated control or exposure")
        pairs[key][r["arm"]] = r
    out = {}
    for field in ("actual", *SIDES):
        records = []
        for group in pairs.values():
            if set(group) != {"off", "current", "stale"}:
                raise ValueError("Incomplete visible trio")
            f, s = group["off"], group["stale"]
            t, w = s["target"], s["writer_goal"]
            if (f["writer_goal"] is not None or w is None or w == t or group["current"]["writer_goal"] != t):
                raise ValueError("Goal or exposure identity changed")
            records.append(dict(off=f["slot"], stale=s["slot"], off_match=f[field] == w, stale_match=s[field] == w,
                                correct_to_writer=f[field] == t and s[field] == w,
                                writer_to_correct=f[field] == w and s[field] == t))
        counts = {k: sum(r[k] for r in records)
                  for k in ("off_match", "stale_match", "correct_to_writer", "writer_to_correct")}
        out[field] = dict(n=len(records), **counts, net=counts["stale_match"]-counts["off_match"], records=records)
    return out


def reproduce(path, design, public, folder):
    plan = load(path/"plan.json")
    inputs = {name: digest((path/name).read_bytes()) for name in SOURCES}
    rows, stats, _ = public.restore(plan, load(path/"actions.json"), load(path/"model-decisions.json"))
    if (canonical(stats) != canonical(load(path/"analysis/scores.json"))
            or canonical({r["slot"]: r["outcome"] for r in rows}) != canonical(load(path/"analysis/paths.json"))):
        raise ValueError("Primary score or path changed")
    assigned = design.allowed_slots(plan)
    cache, entries = {}, []
    groups = defaultdict(list)
    for row in rows:
        if not row.get("visible", True):
            continue
        owner = assigned[row["slot"]]["block"]
        scene = design.world_of(owner, row)
        key = owner, row["heldout"], row["menu_seed"], row["width"], row["rotation"], row["target"]
        if key not in cache:
            base, layout = files(folder/str(len(cache)), scene, row["heldout"], row["menu_seed"])
            cache[key] = base, layout, products(base, row["target"])
        base, layout, labels = cache[key]
        task = stage(base, scene) if design is mirror39_design else staged(base, scene, row["incumbent"])
        result = witness(task, layout, labels, row)
        who = row["writer"]
        if who is not None:
            lesson = plan["acquisition"][who-1]["lesson"]
            if lesson["owner"] != who:
                raise ValueError("Wrong author")
            goal = PAIRS.index(tuple(lesson["orders"]))
        else:
            goal = None
        item = dict(**result, writer_goal=goal, panel=owner)
        entries.append(item)
        groups[row["arm"]].append(item)
    return dict(inputs=inputs, original_paths=len(rows), hidden_excluded=len(rows)-len(entries),
                visible=aggregate(entries), arms={k: aggregate(v) for k, v in groups.items()},
                widths={str(w): aggregate([r for r in entries if r["width"] == w]) for w in range(1, 5)},
                contrasts=None if design is conflict30_design else contrast(entries), rows=entries)


def audit(root):
    with TemporaryDirectory() as tmp:
        studies = {d.STUDY: reproduce(root/d.STUDY, d, p, Path(tmp)/d.STUDY) for d, p in STUDIES}
    return dict(model_calls=0, post_hoc=True, interventions=["east", "west"], studies=studies)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    options = parser.parse_args()
    save(options.output, audit(options.root))
