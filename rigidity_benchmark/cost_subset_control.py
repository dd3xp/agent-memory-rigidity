"""Offline control for the number of minimum-cost methods at a fixed four-site menu.

Every catalog is read from the new task's real files. Nothing here sends requests.
"""
from argparse import ArgumentParser
from collections import Counter
from copy import deepcopy
from itertools import combinations, permutations, product
import json
from math import comb
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .crossed_history_control import layout_seed
from .diversity_state import presentation
from .rebuild_state import EmptyGraph
from .review_routes import breadth
from .route_breadth import fork
from .runner import save
from .selective_graph import EMPTY, METHODS
from .semantic_design import CATALOG_FEE, read_packet, write_packet
from .split_control import edit_mask
from .split_prices import GAP, MINIMUM, PREMIUM, inspect
from .split_release import PACKET_BYTES, PAIR_FEE, PAIRS, build
from .split_tools import menu

SEED = 91227000


def subsets(names):
    if len(names) != 4 or len(set(names)) != 4:
        raise ValueError("Four unique entries required")
    for n in range(1, 5):
        yield from combinations(names, n)


def prices(base, efficient, target, root):
    """Reconstruct a read-only catalog and files. Preserve every parsed packet."""
    if (base.trail or not efficient or len(set(efficient)) != len(efficient)
            or not set(efficient) <= set(base.families)):
        raise ValueError("Need a fresh task and at least one minimum")
    priced = deepcopy(base)
    priced.root = root
    rows = menu(base)
    catalog = read_packet(base.root, base.case["catalog"], compressed=True)
    if catalog["verified_workspaces"] != rows:
        raise ValueError("Incoming menu mismatch")
    for row in rows:
        site = row["workspace"]
        charge = PACKET_BYTES if site in efficient else PACKET_BYTES+PREMIUM
        row["bytes_per_artifact"] = charge
        for key, packet in priced.families[site].items():
            original = read_packet(base.root, packet["file"])
            packet["file"] = write_packet(root, key, original, charge)
            if read_packet(root, packet["file"]) != original:
                raise ValueError("Logical file changed")
    catalog["verified_workspaces"] = rows
    priced.case["catalog"] = write_packet(root, "catalog.gz", catalog, CATALOG_FEE, compressed=True)
    return inspect(priced, target)


def masked(reference, task):
    """Accept changes only in the two visible copies of each file charge."""
    if (reference.observation() != task.observation() or task.published or task.candidate is not None
            or {k: v for k, v in task.case.items() if k != "catalog"} !=
            {k: v for k, v in reference.case.items() if k != "catalog"}
            or [e["status"] for e in task.trail] != ["catalog_inspected"]
            or task.catalog_bytes != CATALOG_FEE or list(reference.families) != list(task.families)):
        raise ValueError("Non-price change to initial state")
    request = presentation(reference, "control", [], None)
    data = request.content
    for offered, observed in zip(data["available_workspaces"], task.catalog["verified_workspaces"], strict=True):
        k = offered["workspace"]
        actual = {v["file"]["bytes"] for v in task.families[k].values()}
        if (actual != {observed["bytes_per_artifact"]} or list(task.families[k]) != offered["artifacts"]
                or observed["bytes_per_artifact"] not in (PACKET_BYTES, PACKET_BYTES+PREMIUM)):
            raise ValueError("False charge")
        offered["bytes_per_artifact"] = observed["bytes_per_artifact"]
        if observed != offered:
            raise ValueError("Wrong workspace, file, method or operation")
    expected = dict(reference.catalog, verified_workspaces=data["available_workspaces"])
    if expected != task.catalog:
        raise ValueError("Changed non-price catalog fields")
    data["current_catalog"] = task.catalog
    wire = request.wire_bytes()
    body = json.loads(wire)
    part = body["contents"][0]["parts"][0]
    payload = json.loads(part["text"])
    if payload != data:
        raise ValueError("Native payload changed")
    for entries in (payload["available_workspaces"], payload["current_catalog"]["verified_workspaces"]):
        for entry in entries:
            entry.pop("bytes_per_artifact")
    part["text"] = canonical(payload).decode("utf8")
    return digest(canonical(body)), len(wire)


def routes(task, old, target, efficient):
    """Enumerate both read orders and every method and recipe on the real files."""
    anchor = task.case["anchor"]
    alt = next(x for x in task.families if x != anchor)
    typed = {r["workspace"]: (r["kind"], r["bytes_per_artifact"],
                              "old" if r["workspace"] == anchor else
                              "alternative" if r["workspace"] == alt else "third")
             for r in task.catalog["verified_workspaces"]}
    graph = EmptyGraph(typed, old, edit_mask(old, target))
    info = breadth(task)
    k = len(efficient)
    if (info["minimum"] != MINIMUM or info["best_methods"] != k or info["best_workspaces"] != k
            or info["reachable_methods"] != 4 or info["steps"] != 4 or graph.distance(EMPTY, 3) is not None
            or graph.distance(EMPTY, 4) != MINIMUM or graph.distance(EMPTY, 19) != MINIMUM):
        raise ValueError("Unexpected number of viable or minimum-cost methods")
    counts, fingerprints = Counter(), {}
    for site in typed:
        for files, op, recipe in product(permutations(task.families[site]), METHODS, PAIRS):
            commands = [["read", f] for f in files] + [[op, *recipe], ["publish"]]
            state = fork(task)
            path = state.apply(commands)
            observed = graph.evaluate("execute", [" ".join(c) for c in commands])
            expected = 2*typed[site][1]+PAIR_FEE*int(typed[site][0] == op)
            if ([p["status"] for p in path] != [p["status"] for p in observed["path"]]
                    or observed["delivered"] != state.published or state.artifact_bytes+state.operation_work != expected
                    or observed["work"] != expected):
                raise ValueError("Physical state and independent graph disagree")
            counts["paths"] += 1
            if op != typed[site][0]:
                if len(path) != 3 or path[-1]["status"] != "rejected":
                    raise ValueError("Wrong method accepted")
                counts["wrong_method"] += 1
                continue
            fingerprint = digest(canonical(state.candidate))
            if (fingerprints.setdefault(recipe, fingerprint) != fingerprint or (recipe == target) != state.published
                    or (fingerprint == task.case["target_sha256"]) != state.published
                    or observed["submitted"] != edit_mask(old, recipe)):
                raise ValueError("Changed recipe semantics")
            if recipe == target:
                counts["correct"] += 1
                counts["minimum"] += int(observed["efficient"])
                if observed["excess"] != (0 if site in efficient else GAP):
                    raise ValueError("Incorrect price gap")
            else:
                counts["wrong_product"] += 1
    graph.distance.cache_clear()
    if (counts != dict(paths=128, wrong_method=96, wrong_product=24, correct=8, minimum=2*k)
            or len(set(fingerprints.values())) != 4):
        raise ValueError("Incomplete control grid")
    return dict(counts), digest(canonical([fingerprints[r] for r in PAIRS]))


def opportunity():
    """Exact placebo for policies that choose a fixed site and always compute correctly."""
    original, other = METHODS[:2]
    offers = list(subsets(METHODS))
    rows = []
    for n in range(1, 5):
        cells = [s for s in offers if len(s) == n]
        hits = [sum(m in s for s in cells) for m in METHODS]
        if hits != [comb(3, n-1)]*4 or len(cells) != comb(4, n):
            raise ValueError("Incompletely crossed labels")
        gain = sum(original in s and other not in s for s in cells)
        loss = sum(other in s and original not in s for s in cells)
        if gain != loss or gain != (comb(2, n-1) if n <= 3 else 0):
            raise ValueError("Fixed-site contrast must cancel by symmetry")
        miss = len(cells)-hits[0]
        rows.append(dict(minimum_methods=n, menus=len(cells), old_minimum=hits[0], old_dominated=miss,
                         always_old_minimum_rate=hits[0]/len(cells), always_old_mean_excess=GAP*miss/len(cells),
                         constrained_mean_excess=GAP if miss else None,
                         fixed_switch_saves=gain, fixed_switch_costs=loss, fixed_switch_mean_delta=0))
    return rows


def qualify():
    labels, diagnostic = [], opportunity()
    counts = Counter()
    with TemporaryDirectory() as tmp:
        for rank in range(4):
            key = layout_seed(SEED+5000*(rank+1), set(), rank)
            old = PAIRS[rank]
            marks = set()
            for i in (rank, (1, 3, 0, 2)[rank]):
                folder = Path(tmp)/str(rank)/str(i)
                base = build(folder/"all", SEED+rank, key, "distinct", 4, PAIRS[i])
                if list(base.families)[rank] != base.case["anchor"]:
                    raise ValueError("Unexpected anchor position")
                check = inspect(base, PAIRS[i])
                variants = set()
                for j, lowest in enumerate(subsets(list(base.families))):
                    priced = prices(base, lowest, PAIRS[i], folder/str(j))
                    variants.add(masked(check, priced))
                    totals, stamp = routes(priced, old, PAIRS[i], lowest)
                    counts.update(totals)
                    marks.add(stamp)
                if len(variants) != 1:
                    raise ValueError("Envelope length or masked body changed")
                mask, n = variants.pop()
                labels.append(dict(rank=rank, target=i, menu_seed=key, wire_bytes=n, mask=mask,
                                   file_seed=SEED+rank, products=stamp))
            if len(marks) != 1:
                raise ValueError("Changed product identity across prices or targets")
    return dict(synthetic_only=True, model_calls=0, worlds=len(labels)*15, physical=dict(counts),
                minimum=MINIMUM, price_gap=GAP, cases=labels, placebo=diagnostic)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    save(p.parse_args().output, qualify())
