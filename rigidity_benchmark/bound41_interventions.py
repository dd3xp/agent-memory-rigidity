"""Post hoc checks on v41. These replace plan fields offline, never an agent decision."""

from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory

from .bound41_public import restore
from .bound_release import closed_choices
from .diversity_state import environment, sites
from .rebuild_state import LEFT, products, start
from .route_breadth import fork
from .runner import load, save
from .split_control import edit_mask
from .split_efficiency import _work
from .split_release import PAIRS, build
from .split_tools import FINAL, answer_for


def environment_matrix(task, menu, target):
    """Rebuild all physical submissions for this scene and match the product hashes."""
    start(task)
    hashes = products(task, PAIRS[0])
    matrix = {}
    for (site, first, recipe), batch in closed_choices(menu).items():
        lab = fork(task)
        steps = answer_for(FINAL, "execute", {"actions": batch}, LEFT)["actions"]
        actions = lab.apply(steps)
        result = "published" if recipe == target else "rejected"
        digest = actions[-1]["state"]["candidate_sha256"]
        if ([a["status"] for a in actions] != ["read", "read", "materialized", result]
                or digest != actions[2]["state"]["candidate_sha256"]
                or hashes[digest] != edit_mask(PAIRS[0], PAIRS[recipe])
                or (digest == task.case["target_sha256"]) != (recipe == target)
                or _work(lab) != 12288):
            raise ValueError("Physical execution or work differs")
        matrix[site, first, recipe] = (result, digest)
    return matrix


def intervention(matrix, route, selected, target):
    if selected == target:
        raise ValueError("No submission error to repair")
    site, first = route[:2]
    rejected, old = matrix[site, first, selected]
    repaired, new = matrix[site, first, target]
    changed = [name for name, a, b in zip(("east", "west"), PAIRS[selected], PAIRS[target])
               if a != b]
    elsewhere = [v for (s, i, p), v in matrix.items() if p == selected and (s, i) != (site, first)]
    if (rejected != "rejected" or repaired != "published" or new == old
            or len(elsewhere) != 7 or set(elsewhere) != {(rejected, old)}):
        raise ValueError("Route altered a product or its status")
    return dict(edited_streams=changed, before=old, after=new, work_each=12288,
                other_routes_attempted=len(elsewhere), route_only_repairs=0)


def cost_delta(pairs):
    if not pairs:
        return dict(n=0)
    return dict(n=len(pairs), fewer_output=sum(o < 0 for i, o in pairs),
                median_output_delta=median(o for i, o in pairs),
                input_delta=sum(i for i, o in pairs), output_delta=sum(o for i, o in pairs))


def analyze(source):
    plan = load(source/"plan.json")
    ledger = load(source/"model-decisions.json")
    rows, stats = restore(plan, load(source/"actions.json"), ledger)
    if stats != load(source/"analysis"/"scores.json"):
        raise ValueError("Mismatched public replay")
    # This diagnostic is restricted to the complete, one-attempt-per-decision archive.
    if any(len(c["physical_attempts"]) != 1 or c["status"] != "completed" for c in ledger):
        raise ValueError("Costs require the unambiguous v41 ledger")
    usage = {c["slot"]: c["physical_attempts"][0]["usage"] for c in ledger}
    by_slot = {r["slot"]: r for r in rows}
    counts, errors, pairs = Counter(), [], {}
    cells = Counter()
    with TemporaryDirectory() as name:
        for scene in stats["scenes"]:
            target, arms = scene["target"], scene["arms"]
            if not all(a["submitted"] for a in arms.values()):
                raise ValueError("This diagnostic needs a product on every arm")
            group = plan["schedule"][scene["block"]-1]
            seed = group["menu_seed"]
            root = Path(name)/str(scene["scene"])
            ref = build(root/"input", group["heldout"], seed, "distinct", 4, PAIRS[target])
            task = environment(root/"task", ref, PAIRS[target], seed, scene["width"], scene["rotation"])
            menu = sites(seed, scene["width"], scene["rotation"])
            matrix = environment_matrix(task, menu, target)
            commands = closed_choices(menu)
            counts["physically_checked"] += len(matrix)
            off = arms["off"]
            for key, a in arms.items():
                slot, route = a["slot"], a["route"]
                choice = route[0], route[1], a["absolute"]
                if (commands[choice] != by_slot[slot]["commands"]
                        or a["delivered"] != (matrix[choice][0] == "published")):
                    raise ValueError("Recorded choice mismatch")
                counts["observed"] += 1
                if key == "off":
                    continue
                delta = tuple(usage[slot][k] - usage[off["slot"]][k]
                              for k in ("input_tokens", "output_tokens"))
                mode = "stable" if key == "matched" else "changed"
                pairs.setdefault(mode, []).append(delta)
                if key == "matched":
                    continue
                source_order = by_slot[slot]["source_order"]
                if (source_order ^ target) not in (1, 2):
                    raise ValueError("Expected a one-side mismatch")
                old_kind = "mixed" if source_order in (1, 2) else "uniform"
                current_kind = "mixed" if target in (1, 2) else "uniform"
                cells[old_kind+"_to_"+current_kind] += 1
                if not off["delivered"]:
                    continue
                pairs.setdefault("still_correct" if a["delivered"] else "lost", []).append(delta)
                if not a["delivered"]:
                    check = intervention(matrix, route, a["absolute"], target)
                    errors.append(dict(slot=slot, scene=scene["scene"], writer=a["writer"],
                                       assigned=source_order, selected=a["absolute"], target=target,
                                       route=route, same_route_as_off=route == off["route"], **check))
    return dict(descriptive_only=True, new_model_calls=0, counts=dict(counts),
                stale_design={f"{a}_to_{b}": cells[f"{a}_to_{b}"]
                              for a in ("mixed", "uniform") for b in ("mixed", "uniform")},
                error_by_writer={str(i): sum(r["writer"] == i for r in errors) for i in range(1, 9)},
                costs_vs_shared_off={k: cost_delta(v) for k, v in pairs.items()}, errors=errors)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, analyze(args.source))
