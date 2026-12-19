"""Offline counterexamples for identifying reuse of labels, positions and methods.

Regenerate the paired v9 release files under a temporary directory. No history, model
or saved response is used. A price relocation edits only two pairs of shard lengths.
"""
from argparse import ArgumentParser
from collections import Counter
from copy import deepcopy
from itertools import combinations, product
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import digest
from .competitive_episode import completion, snapshot
from .competitive_tools import CompetitiveRequest
from .repetition_design import BLOCKS, SOURCE, STUDY, WORLDS, conditions
from .runner import load, save
from .semantic_design import CATALOG_FEE, OPERATION_FEE, RECIPE, read_packet, write_packet
from .strategy_lab import MINIMUM, StrategyTask, build

ORDERS = ("original", "transposed")
POLICIES = ("label", "position", "method_then_price", "price")
MOVED = "same_method"


def price(entry):
    return OPERATION_FEE + sum(a["bytes"] for a in entry["artifacts"])


def counterfactual(task, anchor, twin, *, move=False, transpose=False):
    """Construct a distinct state. Leave the original files and their descriptors intact."""
    if anchor == twin:
        raise ValueError("A and B must differ")
    case, layout = deepcopy(task.case), deepcopy(task.layout)
    catalog = read_packet(task.root, case["catalog"], compressed=True)
    entries = catalog["verified_workspaces"]
    by_label = {e["workspace"]: e for e in entries}
    a, b = by_label[anchor], by_label[twin]
    if not a["kind"] == b["kind"] == "materialize":
        raise ValueError("Cannot relocate a price between different computations")
    folder = f"control-{int(move)}-{int(transpose)}"
    root = task.root / folder
    root.mkdir(exist_ok=False)
    if move:
        if (price(a), price(b)) != (MINIMUM, 9216):
            raise ValueError("Price relocation requires a low-price A and a high-price B")
        families = layout["variants"][case["world"]]["families"]
        for x, y in zip(a["artifacts"], b["artifacts"], strict=True):
            dx, dy = (families[t["artifact"].split("/")[0]][t["artifact"]] for t in (x, y))
            left, right = (read_packet(task.root, d["file"]) for d in (dx, dy))
            if left != right or dx["coverage"] != dy["coverage"]:
                raise ValueError("Different data dependencies at the two addresses")
            x["bytes"], y["bytes"] = y["bytes"], x["bytes"]
            for file, descriptor, content in ((x, dx, left), (y, dy, right)):
                descriptor["file"] = write_packet(
                    task.root, folder + "/" + file["artifact"], content, file["bytes"])
    if transpose:
        i, j = entries.index(a), entries.index(b)
        entries[i], entries[j] = entries[j], entries[i]
    case["catalog"] = write_packet(task.root, folder + "/catalog.gz", catalog, CATALOG_FEE, compressed=True)
    return StrategyTask(task.root, layout, case)


def choices(entries, anchor, old_position):
    """Four external policies. The method policy uses A to break ties within its method."""
    same = [e for e in entries if e["kind"] == "materialize"]
    by_method = min(same, key=lambda e: (price(e), e["workspace"] != anchor, e["workspace"]))
    cheapest = min(entries, key=lambda e: (price(e), e["workspace"]))
    return {"label": anchor, "position": entries[old_position]["workspace"],
            "method_then_price": by_method["workspace"], "price": cheapest["workspace"]}


def check_paths(task, level):
    """Validate every first entry against actual files, both orders and exact publication."""
    probe = StrategyTask(task.root, task.layout, task.case)
    probe.apply([["inspect_catalog"]])
    entries = probe.catalog["verified_workspaces"]
    if (len(entries) != 8 or set(task.families) != {e["workspace"] for e in entries}
            or len({e["kind"] for e in entries if price(e) == MINIMUM}) != level
            or sum(price(e) == MINIMUM for e in entries) != level
            or probe.catalog_bytes != CATALOG_FEE or completion(probe, 2)["additional_work"] != MINIMUM):
        raise ValueError("Opportunity or price count changed")
    losses = {}
    for entry, recipe in product(entries, RECIPE.values()):
        trial = StrategyTask(task.root, task.layout, task.case)
        trial.apply([["inspect_catalog"]])
        reads = [["read", a["artifact"]] for a in entry["artifacts"]]
        trial.apply(reads[:1])
        remaining = completion(trial, 1)
        loss = trial.artifact_bytes + remaining["additional_work"] - MINIMUM
        if loss != price(entry) - MINIMUM or loss not in (0, 3072):
            raise ValueError("First read changed the attainable minimum incorrectly")
        losses[entry["workspace"]] = loss
        trial.apply(reads[1:] + [[entry["kind"], recipe], ["publish"]])
        success = recipe == RECIPE[task.case["contract"]]
        if (trial.published != success or trial.artifact_bytes + trial.operation_work != price(entry)
                or trial.actions_used != 5 or trial.catalog_bytes != CATALOG_FEE):
            raise ValueError("Delivered outcome, length or cost mismatch")
    return entries, losses


def layouts():
    """Count each distinct held-out physical menu once, irrespective of history and arm."""
    for c in conditions():
        if c["phase"] == "evaluation" and c["sequence"] == "repeat":
            yield c


def distinguishing_panels(cases, level):
    """Smallest sets of binary loss observations separating the four specified policies."""
    signatures = {}
    for r in cases:
        if r["level"] == level:
            key = r["panel"] + "/" + r["order"]
            bits = tuple(int(r["first_loss"][p] > 0) for p in POLICIES)
            if signatures.setdefault(key, bits) != bits:
                raise ValueError("Loss signature differs by rule or block")
    for size in range(1, len(signatures)+1):
        covers = []
        for keys in combinations(sorted(signatures), size):
            vectors = set(zip(*(signatures[k] for k in keys)))
            if len(vectors) == len(POLICIES):
                covers.append(list(keys))
        if covers:
            return {"minimum": size, "panels": covers}
    return {"minimum": None, "panels": []}


def verify(graphs):
    if graphs["study"] != STUDY:
        raise ValueError("Need frozen v9 layouts")
    physical = {c["folder"]: c for c in graphs["evaluation"]}
    cases, blind, totals = [], {}, {}
    with TemporaryDirectory() as tmp:
        for c in layouts():
            a, b = c["anchor"], c["other"]
            frozen = physical[c["folder"]]
            task = build(Path(tmp)/c["folder"], c["records_seed"], c["world"], c["panel"], c["level"],
                         menu_seed=c["menu_seed"])
            if (frozen["families"] != task.families or any(frozen[k] != v for k, v in task.case.items())
                    or any(frozen[k] != v for k, v in c.items())):
                raise ValueError("Original v9 physical menu changed")
            task.case["layout"] = c["layout"]
            initial = read_packet(task.root, task.case["catalog"], compressed=True)["verified_workspaces"]
            position = [e["workspace"] for e in initial].index(a)
            for move, order in product((False, True) if c["panel"] == "fixed" else (False,), ORDERS):
                panel = MOVED if move else c["panel"]
                if move or order != "original":
                    obj = counterfactual(task, a, b, move=move, transpose=order != "original")
                else:
                    obj = task
                request = CompetitiveRequest("formal-0001", SOURCE, snapshot(obj, [], None, None, 0, None))
                if blind.setdefault(c["block"], request.sha256) != request.sha256:
                    raise ValueError("Manipulation visible before catalog lookup")
                entries, losses = check_paths(obj, c["level"])
                if sorted(map(price, initial)) != sorted(map(price, entries)):
                    raise ValueError("Price distribution changed")
                base = {e["workspace"]: e for e in initial}
                for e in entries:
                    old = base[e["workspace"]]
                    if e["kind"] != old["kind"] or ((move and e["workspace"] in (a, b)) != (price(e) != price(old))):
                        raise ValueError("Unexpected change beyond assigned prices")
                pick = choices(entries, a, position)
                key = panel + "/" + order
                result = totals.setdefault(key, Counter())
                result["menus"] += 1
                for name, workspace in pick.items():
                    result[name] += int(losses[workspace] > 0)
                cases.append({"block": c["block"], "world": c["world"], "level": c["level"],
                              "panel": panel, "order": order, "anchor": a, "twin": b, "choices": pick,
                              "first_loss": {p: losses[slot] for p, slot in pick.items()}})
    if len(cases) != BLOCKS * len(WORLDS) * (4+4+3) * 2 or len(blind) != BLOCKS:
        raise ValueError("Incomplete control grid")
    original = [r for r in cases if r["panel"] != MOVED and r["order"] == "original"]
    if any(len({r["choices"][p] for p in POLICIES[:3]}) != 1 for r in original):
        raise ValueError("Original v9 policy equivalence broken")
    return {"mode": "offline_constructive_counterexample", "model_requests": 0,
            "original_menus": len(original), "menus": len(cases), "executed_paths": len(cases)*8*2,
            "loss_separation": {str(n): distinguishing_panels(cases, n) for n in range(1, 5)},
            "blind_groups": len(blind), "count_with_loss_by_policy": totals, "cases": cases}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("graphs", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = verify(load(args.graphs))
    save(args.output, data | {"graphs_sha256": digest(args.graphs.read_bytes())})
