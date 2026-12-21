"""Post hoc sensitivity analysis on v28 only. No failed product existed in v28."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import digest
from .diversity_state import environment
from .runner import load, save
from .split_release import PAIRS, build
from .symmetric_repair import World, decompose

PINS = {
    "plan.json": "979d3791971d6639e5c6f92964f62e1632a05a9ed1c5eb38dce462ab836621b9",
    "actions.json": "bd1f32b13abd2dd329248f3a42e694b4bda5fc4e6f02bf0b86609b6f944ae9ab",
    "analysis/scores.json": "9cccd62b1a462d50899c2f492368bc3249dce02d69917558d59e8b84b63c2418",
}
# A leaves West wrong, B leaves East wrong. The v28 names index the error.
ROLES = ("none", "matched", "west", "east")


def _compare(directory, group, cell, actions):
    """Compare the two competing paths and the successful no-history path."""
    goal, seed = PAIRS[cell["target"]], group["menu_seed"]
    base = build(directory/"ref", group["heldout"], seed, "distinct", 4, goal)
    task = environment(directory/"files", base, goal, seed, cell["width"], cell["rotation"])
    names, hashes, costs, methods = {}, {}, {}, {}
    for role in ("none", "west", "east"):
        row = cell[role]
        commands = actions[row["slot"]]
        if (len(commands) != 4 or commands[-1] != "publish"
                or not all(cmd.startswith("read ") for cmd in commands[:2])):
            raise ValueError("Re-examine a changed path before attributing its contents")
        key1, key2 = [cmd.split()[1] for cmd in commands[:2]]
        family = task.families[key1.split("/")[0]]
        names[role] = [key1, key2]
        hashes[role] = [family[k]["file"]["sha256"] for k in (key1, key2)]
        methods[role] = commands[-2].split()[0]
        costs[role] = row["work"]
    return dict(names=names, ordered_file_hashes=hashes, methods=methods, work=costs,
                same_names=len({tuple(x) for x in names.values()}) == 1,
                same_bytes=len({tuple(x) for x in hashes.values()}) == 1,
                same_method=len(set(methods.values())) == 1, same_cost=len(set(costs.values())) == 1)


def analyze(folder):
    for filename, pin in PINS.items():
        if digest((folder/filename).read_bytes()) != pin:
            raise ValueError("Expected the pinned public v28 release")
    groups = {g["owner"]: g for g in load(folder/"plan.json")["schedule"]}
    actions = {r["slot"]: r["commands"] for r in load(folder/"actions.json")["decisions"]}
    scores = load(folder/"analysis/scores.json")
    rows, totals = [], Counter()
    for cell in scores["scenes"]:
        world = World(cell["block"] - 1, cell["width"], cell["target"])
        if tuple(cell[k]["source"] for k in ROLES) != world.writers:
            raise ValueError("The history roles are not exchangeable")
        decisions = {k: cell[k]["absolute"] for k in ROLES}
        result = decompose(world, *decisions.values())
        if result["score"] != cell["delta"]:
            raise ValueError("Incorrect direction")
        totals.update(result)
        totals["total"] += 1
        totals["forward"] += result["crossover"] == 1
        totals["reverse"] += result["crossover"] == -1
        detail = None
        if result["lost_crossover"]:
            with TemporaryDirectory() as tmp:
                detail = _compare(Path(tmp), groups[cell["block"]], cell, actions)
            totals["same_named_routes"] += all(detail[k] for k in ("same_names", "same_method", "same_cost"))
            totals["same_file_content"] += all(detail[k] for k in ("same_bytes", "same_method", "same_cost"))
        rows.append(dict(block=cell["block"], target=world.target, width=world.width,
                         slots={k: cell[k]["slot"] for k in ROLES}, products=decisions,
                         breakdown=result, baseline_comparison=detail))
    if totals["score"] != scores["registered"]["net"] or totals["total"] != 32:
        raise ValueError("v28 registered contrast changed")
    return dict(model_calls=0, scope="retrospective v28, no rejected product", post_hoc=True,
                inputs=PINS, summary=dict(totals), scenes=rows)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, analyze(args.source))
