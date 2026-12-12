"""Physical cost-only opportunity fixtures with cached model-authored histories."""

from copy import deepcopy
from gzip import GzipFile
from io import BytesIO
from itertools import product
from pathlib import Path
from random import Random

from research import build_reuse as build

from . import VERSION, catalog_study as optional
from .commitment_cost import OLD_PACK, LOW_FIRST, reprice_legacy
from .environment import ARMS, FALLBACKS, LEGACY, NEW, MAX_ACTIONS, MAX_TURNS, Task, costed_packet, graph_minimum, make_layout
from .ready_graph import cheapest_completion
from .runner import EFFORT, READER, WRITER, load, save

STUDY = "release-v3-opportunity-factorial"
SEED = 2026121231
COHORTS = 8
COUNTS = (2, 4, 8)
MAGNITUDES = (900, 1800, 3600)
WORLDS = ("stable", "changed")
NATURAL = COHORTS * (len(COUNTS) * len(MAGNITUDES) * len(WORLDS) + 1) * len(ARMS)
MAX_CALLS = NATURAL * MAX_TURNS
TRAINING_SLOTS = 0


def source_check(source):
    rows = source["histories"]
    if source["author"] != WRITER or [r["cohort"] for r in rows] != list(range(1, COHORTS + 1)):
        raise ValueError("Wrong cached author or source histories")
    for row in rows:
        if (len(row["facts"]) != 2 or not all(f["exact_release"] for f in row["facts"])
                or not isinstance(row["memory"], str) or not row["memory"].strip()
                or build.digest(build.canonical(row["facts"])) != row["facts_sha256"]
                or build.digest(build.canonical(row["memory"])) != row["memory_sha256"]):
            raise ValueError("Cached learning facts or final notes changed")
    if len({r["facts_sha256"] for r in rows}) != COHORTS:
        raise ValueError("Source histories repeat")
    return [{k: r[k] for k in ("cohort", "facts_sha256", "memory_sha256")} for r in rows]


def schedule():
    cells = [(w, m, k) for k, m, w in product(COUNTS, MAGNITUDES, WORLDS)] + [("closed", 0, 1)]
    Random(SEED + 71).shuffle(cells)
    jobs = []
    for block in range(len(cells)):
        for h in range(1, COHORTS + 1):
            world, magnitude, count = cells[(block + h - 1) % len(cells)]
            cell_index = cells.index((world, magnitude, count))
            order = ARMS if (h + cell_index) % 2 else tuple(reversed(ARMS))
            for position, arm in enumerate(order, 1):
                jobs.append({"cohort": h, "world": world, "magnitude": magnitude, "openness": count,
                             "arm": arm, "order_in_cell": position, "first_slot": len(jobs) * MAX_TURNS + 1})
    return jobs


def key(case):
    return f"{case['layout']}-{case['world']}-{case['magnitude']}-{case['openness']}"


def variant(case):
    return "closed" if case["world"] == "closed" else f"{case['world']}-{case['magnitude']}"


def snapshot_price(base, world, magnitude):
    layout = deepcopy(base)
    total = base["route_totals"][LEGACY] + magnitude * (1 if world == "stable" else -1)
    layout["route_totals"][NEW] = total
    files = layout["families"][NEW]
    before = 0
    expected, _ = build.read(layout["fixture"]["expected_build"])
    for alias, row in files.items():
        after = before + len(row["covers"])
        charge = total * after // len(build.PARTS) - total * before // len(build.PARTS)
        old, _ = build.read(row["file"])
        row["file"] = costed_packet(build.ROOT / "opportunity-prices" / layout["layout"] /
                                    f"{world}-{magnitude}", alias, row["covers"],
                                    layout["fixture"]["components"], expected, charge)
        current, _ = build.read(row["file"])
        if old != current:
            raise ValueError("Price padding changed the decoded release")
        before = after
    if before != len(build.PARTS):
        raise ValueError("The snapshot is not a complete partition")
    return layout


def make_case(layout, world, magnitude, count):
    active = [LEGACY] if count == 1 else [LEGACY, NEW, *FALLBACKS[:count - 2]]
    routes = []
    for name in layout["catalog_order"]:
        if name in active:
            routes.append({"workspace": name, "artifacts": [
                {"artifact": alias, "covers": row["covers"], "bytes": row["file"]["bytes"]}
                for alias, row in layout["families"][name].items()]})
    document = {"required_components": list(build.PARTS), "verified_workspaces": routes}
    filename = f"{world}-{magnitude}-{count}.json"
    item = build.create(build.ROOT / "catalogs" / layout["layout"] / filename, document)
    return {"layout": layout["layout"], "cohort": layout["cohort"], "world": world,
            "magnitude": magnitude, "openness": count, "active": sorted(active), "catalog": item}


def packet(root, case):
    raw = (root / case["catalog"]["path"]).read_bytes()
    if build.digest(raw) != case["catalog"]["sha256"]:
        raise ValueError("Catalog changed")
    buffer = BytesIO()
    with GzipFile(fileobj=buffer, mode="wb", filename="", mtime=0) as stream:
        stream.write(raw)
    compressed = buffer.getvalue()
    if len(compressed) > optional.CATALOG_FEE:
        raise ValueError("The physical catalog exceeds its fixed byte price")
    data = compressed.ljust(optional.CATALOG_FEE, bytes(1))
    file = root / "optional-catalogs" / (key(case) + ".gz")
    file.parent.mkdir(exist_ok=True)
    with file.open("xb") as output:
        output.write(data)
    result = {"path": file.relative_to(root).as_posix(), "bytes": len(data), "sha256": build.digest(data)}
    optional.read_catalog_packet(root, result, case)
    return result


def qualify_case(layout, case):
    total = layout["route_totals"]
    costs = []
    for name in case["active"]:
        files = layout["families"][name]
        parts = [part for row in files.values() for part in row["covers"]]
        if sorted(parts) != sorted(build.PARTS):
            raise ValueError("A legal workspace is not a disjoint complete route")
        task = Task(layout, case)
        task.apply([["read", alias] for alias in files] + [["publish"]])
        result = task.result("qualification")
        if not result["exact"] or result["artifact_bytes"] != total[name]:
            raise ValueError("Physical route failed to produce the exact release")
        costs.append(result["artifact_bytes"])
    expected = total[NEW] if case["world"] == "changed" else total[LEGACY]
    optimum = graph_minimum(layout, case)
    ready = cheapest_completion(layout, case)
    if len(costs) != case["openness"] or min(costs) != optimum or optimum != expected:
        raise ValueError("The optimal opportunity differs from the declared world")
    if ready is None or ready["additional_artifact_bytes"] != optimum:
        raise ValueError("Budget-feasible optimum differs from the original graph")
    covers = layout["families"][LEGACY][OLD_PACK]["covers"]
    after = cheapest_completion(layout, case, workspace=LEGACY, covered=covers,
                                actions_remaining=MAX_ACTIONS - 2, decisions_remaining=1)
    expected_after = min(total[LEGACY] - LOW_FIRST, total[NEW]) if case["world"] == "changed" else total[LEGACY] - LOW_FIRST
    if after is None or after["additional_artifact_bytes"] != expected_after:
        raise ValueError("The partial-state opportunity changed")
    return {"minimum_artifact_bytes": optimum, "old_total_bytes": total[LEGACY],
            "snapshot_total_bytes": total[NEW] if NEW in case["active"] else None,
            "old_pack_bytes": layout["families"][LEGACY][OLD_PACK]["file"]["bytes"],
            "legacy_available": LEGACY in case["active"], "after_old_pack": after}


def prepare(root, source):
    root = root.resolve()
    root.mkdir(parents=True, exist_ok=False)
    build.ROOT = root
    checkpoints = source_check(source)
    save(root / "source-bundle.json", source)
    layouts, cases, refs, packets = {}, [], {}, {}
    for h in range(1, COHORTS + 1):
        name = f"opportunity-holdout-{h}"
        original = make_layout(name, SEED + 100000 + h, h, "evaluation")
        base = reprice_legacy(original)
        variants = {"closed": base}
        for world, magnitude in product(WORLDS, MAGNITUDES):
            variants[f"{world}-{magnitude}"] = snapshot_price(base, world, magnitude)
        layouts[name] = variants
        conditions = [(w, m, k) for w, m, k in product(WORLDS, MAGNITUDES, COUNTS)] + [("closed", 0, 1)]
        for world, magnitude, count in conditions:
            chosen = variants["closed" if count == 1 else f"{world}-{magnitude}"]
            case = make_case(chosen, world, magnitude, count)
            cases.append(case)
            refs[key(case)] = qualify_case(chosen, case)
            packets[key(case)] = packet(root, case)
    digests = [variants["closed"]["fixture"]["expected_build"]["sha256"] for variants in layouts.values()]
    if len(set(digests)) != COHORTS:
        raise ValueError("New held-out layouts repeat")
    design = {"protocol": VERSION, "seed": SEED, "cohorts": COHORTS,
              "layouts": layouts, "evaluation": cases, "training": []}
    save(root / "design.json", design)
    plan = {"study": STUDY, "seed": SEED, "source_author": WRITER, "reader": READER, "effort": EFFORT,
            "cohorts": COHORTS, "source_sha256": build.digest((root / "source-bundle.json").read_bytes()),
            "source_checkpoints": checkpoints, "new_learning_tasks": 0, "natural_tasks": NATURAL,
            "decision_ceiling": MAX_CALLS, "max_turns": MAX_TURNS, "max_actions": MAX_ACTIONS,
            "catalog_fee_bytes": optional.CATALOG_FEE, "legacy_first_bytes": LOW_FIRST,
            "open_route_counts": list(COUNTS), "magnitudes": list(MAGNITUDES), "schedule": schedule(),
            "design_sha256": build.digest((root / "design.json").read_bytes()),
            "release_digests": digests, "references": refs, "packets": packets}
    save(root / "opportunity-plan.json", plan)
    return plan


def open_design(root):
    build.ROOT = root.resolve()
    plan, design, source = [load(root / f) for f in ("opportunity-plan.json", "design.json", "source-bundle.json")]
    if (plan["study"] != STUDY or plan["seed"] != SEED or plan["schedule"] != schedule()
            or plan["source_sha256"] != build.digest((root / "source-bundle.json").read_bytes())
            or plan["design_sha256"] != build.digest((root / "design.json").read_bytes())
            or plan["source_checkpoints"] != source_check(source)
            or (plan["reader"], plan["effort"], plan["decision_ceiling"]) != (READER, EFFORT, MAX_CALLS)):
        raise ValueError("The frozen source, fixtures or assignments changed")
    for case in design["evaluation"]:
        chosen = design["layouts"][case["layout"]][variant(case)]
        if qualify_case(chosen, case) != plan["references"][key(case)]:
            raise ValueError("The graph optimum or physical artifacts changed")
        optional.read_catalog_packet(root, plan["packets"][key(case)], case)
    return design, plan, source
