"""Compare submitted bytes and the executed route for each matched four-way scene."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical
from .receipt_conflict_control import files
from .runner import load, save
from .symmetric40_design import ARMS, world_of
from .symmetric40_measures import stratify
from .symmetric40_public import details, restore


def _route(row, task, submitted):
    """Mask only processing arguments. Preserve every real edge, including failed reads."""
    aliases, hashes, methods, edges = [], [], [], []
    for cmd, step in zip(row["commands"] or [], row["outcome"]["path"]):
        name, *args = cmd.split()
        if step["status"] == "read":
            workspace = args[0].split("/")[0]
            file = task.families[workspace][args[0]]["file"]
            aliases.append(args[0])
            hashes.append(file["sha256"])
        if step["status"] == "materialized":
            methods.append(name)
        edges.append([name, step["cost"]])
    return dict(slot=row["slot"], submitted=submitted, aliases=aliases, hashes=hashes,
                methods=methods, edges=edges, work=row["outcome"]["work"],
                delivered=row["outcome"]["delivered"])


def _compare(paths, keys):
    rows = [paths[k] for k in keys]
    if any(r["submitted"] is None for r in rows):
        return "missing"
    if any(not r["methods"] for r in rows):
        return "direct"
    for field in ("work", "edges", "methods", "hashes", "aliases"):
        if len({canonical(r[field]) for r in rows}) != 1:
            return "different_" + field
    return "same_aliases"


def _pair(left, right, old):
    x, y = left["submitted"], right["submitted"]
    ok = left["delivered"] + right["delivered"]
    if old is not None and (x, y) == (old, old):
        return "old_both"
    if x is None or y is None:
        return "missing"
    if ok == 2:
        return "correct_both"
    if x == y:
        return "same_other"
    return "different"


def paired(folder):
    plan = load(folder/"plan.json")
    public = load(folder/"actions.json")
    ledger = load(folder/"model-decisions.json")
    rows, scores, _ = restore(plan, public, ledger)
    stats = stratify(list(details(plan, rows, ledger, public["pipe_required"])), scores)
    if stats != load(folder/"analysis/strata.json"):
        raise ValueError("Recompute strata from public commands before comparing routes")
    data = {r["slot"]: r for r in rows}
    pairs = defaultdict(list)
    scenes, counts, grade = [], Counter(), Counter()
    with TemporaryDirectory() as root:
        for c in stats["cases"]:
            records = {k: data[c["slots"][k]] for k in ARMS}
            reference = records["off"]
            w = world_of(c["quartet"], reference)
            task, _ = files(Path(root)/str(c["scene"]), w, reference["heldout"], reference["menu_seed"])
            paths = {k: _route(records[k], task, c["product"][k]) for k in ARMS}
            entry = dict(scene=c["scene"], score=c["score"], shared_success=c["shared_success"],
                         panel=w.panel, width=w.width, target=w.target, paths=paths)
            for name, keys in (("ab", ("A", "B")), ("off_ab", ("off", "A", "B")), ("all", ARMS)):
                entry[name] = _compare(paths, keys)
            grade[entry["ab"]] += 1
            for k in ("off", "A", "B"):
                old = None if k == "off" else w.target ^ (1 if k == "A" else 2)
                pairs[w.panel, w.width, records[k]["writer"]].append((w.target, old, k, paths[k]))
            scenes.append(entry)
    mirrored = []
    for (panel, width, source), records in pairs.items():
        (t, a, one, left), (u, b, two, right) = sorted(records)
        if a != b or t ^ u != 3 or ((one, two) != ("off", "off") and {one, two} != {"A", "B"}):
            raise ValueError("Workflow not reassigned on the complementary target")
        outcome = _pair(left, right, a)
        role = "off" if source is None else "writer"
        counts[role + "_" + outcome] += 1
        mirrored.append(dict(panel=panel, width=width, source=source, old=a, slots=[left["slot"], right["slot"]],
                             targets=[t, u], products=[left["submitted"], right["submitted"]], pattern=outcome))
    if len(mirrored) != 24*scores["eligible"]:
        raise ValueError("Expected one off and two same-author pairs per mirror")
    return dict(scenes=scenes, mirror_pairs=mirrored, mirror_counts=dict(counts), route_counts=dict(grade))


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("output", type=Path)
    options = cli.parse_args()
    save(options.output, paired(options.source))
