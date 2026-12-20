"""Vary the number of processing methods while holding four paid workspaces fixed.

Offline design check. No model adapter, generated workflow, or live assignment.
"""
from argparse import ArgumentParser
from collections import Counter
from itertools import permutations, product
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .rebuild_state import EmptyGraph, measure, presentation, products
from .runner import save
from .selective_control import target_for
from .selective_graph import EMPTY, METHODS
from .semantic_design import CATALOG_FEE, read_packet, write_packet
from .split_prices import inspect
from .split_release import PACKET_BYTES, PAIRS, SplitRelease, build
from .split_tools import menu


def layouts():
    """Entry zero always has the original method. Add one new method per rewrite."""
    original, *alternatives = METHODS
    yield 1, 0, (original,)*4
    for shift in range(3):
        a, b, c = alternatives[shift:] + alternatives[:shift]
        yield 2, shift, (original, a, a, a)
        yield 3, shift, (original, a, a, b)
        yield 4, shift, (original, a, c, b)


def panel(root, reference, kinds):
    """Reuse file CONTENT only. Each selected entry has two separately readable files."""
    anchor = reference.case["anchor"]
    source = {item["kind"]: item["workspace"] for item in menu(reference)}
    if (set(source) != set(METHODS) or len(kinds) != 4 or kinds[0] != METHODS[0]
            or not set(kinds) <= set(METHODS) or source[METHODS[0]] != anchor):
        raise ValueError("Need a four-method reference and a fixed original entry")
    sites = [anchor, *(site for site in reference.families if site != anchor)]
    labels = dict(zip(sites, kinds, strict=True))
    families = {}
    for site in reference.families:
        contents = reference.families[source[labels[site]]]
        family = {}
        for i, artifact in enumerate(contents.values()):
            key = f"{site}/{i}"
            value = read_packet(reference.root, artifact["file"])
            f = write_packet(root, key, value, PACKET_BYTES)
            if f["sha256"] != artifact["file"]["sha256"]:
                raise ValueError("Packet was re-encoded differently")
            family[key] = {"coverage": list(artifact["coverage"]), "file": f}
        families[site] = family
    case = dict(reference.case)
    result = SplitRelease(root, {"variants": {"split": {"families": families}}}, case)
    catalog = read_packet(reference.root, case["catalog"], compressed=True)
    catalog["verified_workspaces"] = menu(result)
    if {r["workspace"]: r["kind"] for r in menu(result)} != labels:
        raise ValueError("Menu does not match physical files")
    case["catalog"] = write_packet(root, "catalog.gz", catalog, CATALOG_FEE, compressed=True)
    return result


def masked_request(task):
    """Compare the actual tool envelope after removing both occurrences of the method vector."""
    wire = presentation(task, "check", [], None).wire_bytes()
    body = json.loads(wire)
    part = body["contents"][0]["parts"][0]
    payload = json.loads(part["text"])
    offered = payload["available_workspaces"]
    verified = payload["current_catalog"]["verified_workspaces"]
    if offered != verified or len(offered) != 4:
        raise ValueError("Missing or inconsistent workspace entries")
    for entry in offered + verified:
        entry.pop("kind")
    part["text"] = canonical(payload).decode("utf8")
    return digest(canonical(body)), len(wire)


def verify_routes(task, old, goal, hashes):
    """Try all operator names, both file orders and all recipes at every entry."""
    anchor = task.case["anchor"]
    first = next(site for site in task.families if site != anchor)
    typed = {r["workspace"]: (r["kind"], PACKET_BYTES,
                              "old" if r["workspace"] == anchor else
                              "alternative" if r["workspace"] == first else "third")
             for r in menu(task)}
    graph = EmptyGraph(typed, old, goal)
    if (graph.distance(EMPTY, 3) is not None or graph.distance(EMPTY, 4) != 12288
            or graph.distance(EMPTY, 19) != 12288):
        raise ValueError("Changed shortest valid path")
    routes = Counter()
    for site in typed:
        for files, method, recipe in product(permutations(task.families[site]), METHODS, PAIRS):
            commands = ["read "+key for key in files] + [" ".join([method, *recipe]), "publish"]
            real = measure(task, old, first, "execute", commands, hashes)
            if graph.evaluate("execute", commands) != real:
                raise ValueError("Physical execution differs from graph")
            legal = typed[site][0] == method
            correct = legal and recipe == target_for(old, goal)
            if (real["delivered"] != correct or real["work"] != 2*PACKET_BYTES + 512*legal
                    or len(real["path"]) != 3 + int(legal)):
                raise ValueError("Wrong operator, target, cost or stopping rule")
            routes["checked"] += 1
            routes["invalid_method"] += int(not legal)
            routes["incorrect_recipe"] += int(legal and not correct)
            routes["correct"] += int(correct)
    graph.distance.cache_clear()
    if routes != {"checked": 128, "invalid_method": 96, "incorrect_recipe": 24, "correct": 8}:
        raise ValueError("Changed path counts")
    return routes


def label_balance(rows):
    """Averaging over rotations balances every backup position and total serialized bytes."""
    if (len(rows) != 10 or {(r["methods"], r["rotation"], tuple(r["labels"])) for r in rows}
            != set(layouts()) or len({r["masked"] for r in rows}) != 1):
        raise ValueError("A panel or common input is missing")
    lengths = {}
    for width in (2, 3, 4):
        chosen = [r for r in rows if r["methods"] == width]
        for i in (1, 2, 3):
            if Counter(r["labels"][i] for r in chosen) != Counter(METHODS[1:]):
                raise ValueError("Unequal backup names by position")
        lengths[width] = sum(r["wire_bytes"] for r in chosen)
    if len(set(lengths.values())) != 1:
        raise ValueError("Unequal total input lengths across rotations")
    return lengths[2]


def check(root):
    totals = Counter()
    panels, markers = [], set()
    for i, old in enumerate(PAIRS):
        seen = None
        for goal in ("neither", "east", "west"):
            here = root/str(i)/goal
            target = target_for(old, goal)
            ref = build(here/"full", 34711+i, 47311+i, "distinct", 4, target)
            rows = []
            for width, shift, labels in layouts():
                task = inspect(panel(here/f"{width}-{shift}", ref, labels), target)
                hashes = products(task, old)
                if seen is None:
                    seen = hashes
                    markers.update(hashes)
                if seen != hashes or len(set(labels)) != width:
                    raise ValueError("Menu alters products or nominal method count")
                masked, size = masked_request(task)
                paths = verify_routes(task, old, goal, hashes)
                rows.append(dict(methods=width, rotation=shift, labels=list(labels),
                                 masked=masked, wire_bytes=size, paths=dict(paths)))
                totals.update(paths)
            panels.append(dict(original=list(old), goal=goal, rows=rows,
                               bytes_per_three_rotations=label_balance(rows)))
    if len(markers) != 16 or len(panels) != 12:
        raise ValueError("Missing physical product or contract")
    return dict(fixture_only=True, model_calls=0, panels=panels, worlds=120,
                checked_routes=dict(totals), workspaces=4, minimum=12288, actions_left=19,
                catalog_work=CATALOG_FEE, correct_routes_per_world=8)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as folder:
        save(args.output, check(Path(folder)))
