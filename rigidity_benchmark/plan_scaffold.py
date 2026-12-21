"""Design checks for a checklist intervention. Use old files and synthetic notes only."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from itertools import product
import json
from math import comb
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .bank_pairing import compose, footprint, records, replay, witnesses
from .diversity_state import environment, sites
from .pair36_design import WIDTHS, check_plan, templates
from .rebuild_state import EmptyGraph, presentation, products
from .runner import load, save
from .selective_graph import METHODS, ORDER
from .split_control import edit_mask
from .split_release import PAIRS, build

CHECKLIST = ("Read both inputs at one workspace.",
             "Process them with that workspace's method.",
             "Publish the result.")


def examples(source, reverse):
    """The same two examples for the source and for its two-bit complement."""
    if type(source) is not int or source not in range(4) or type(reverse) is not bool:
        raise ValueError("Bad source or display flag")
    pair = (source ^ 1, source ^ 2)
    return pair[::-1] if reverse else pair


def cell(panel, width, permutation):
    if (type(panel) is not int or panel not in range(4) or type(width) is not int or width not in WIDTHS
            or any(type(x) is not int for x in permutation) or sorted(permutation) != list(range(4))):
        raise ValueError("Expected a panel, width and permutation of the four order pairs")
    return permutation[panel ^ (width-1)]


def layouts():
    """Balance first example by panel, width, and the source's previous product."""
    return [t for t in templates()
            if Counter(i ^ (w-1) for i, widths in enumerate(t) for w in widths) == dict.fromkeys(range(4), 2)]


def outline(req, enabled):
    if type(enabled) is not bool or "completion_checklist" in req.content:
        raise ValueError("Checklist already assigned or invalid")
    req.content["completion_checklist"] = list(CHECKLIST) if enabled else []
    return req


def normalized(wire, facts, note, enabled):
    """Mask only the two interventions and then the current view requirement."""
    body = json.loads(wire)
    part = body["contents"][0]["parts"][0]
    x = json.loads(part["text"])
    if (canonical(body) != wire or x["historical_facts"] != facts or len(facts) != 2
            or x["state"]["actions_left"] != 19 or x["decisions_left"] != 1
            or ("saved_experience" in x) != (note is not None) or x.pop("saved_experience", None) != note
            or x.pop("completion_checklist") != (list(CHECKLIST) if enabled else [])):
        raise ValueError("Condition mismatch")

    def masked():
        part["text"] = canonical(x).decode("utf8")
        return digest(canonical(body))

    scene = masked()
    x["current_catalog"].pop("current_view_contract")
    return scene, masked()


def sign_tail(gains, losses):
    if any(type(k) is not int or k < 0 for k in (gains, losses)) or gains+losses > 32:
        raise ValueError("Invalid discordance counts")
    n = gains + losses
    return sum(comb(n, i) for i in range(n+1) if abs(2*i-n) >= abs(gains-losses)) / (2**n)


def screen(root, group, width, bank, source):
    """Use the old physical files for feasibility only. No future data draw."""
    rank = group["owner"]-1
    seed = group["menu_seed"]
    options = seed, width, rank % 3 if width > 1 else 0
    menu = sites(*options)
    owner = group["sources"][group["contracts"].index(source)]
    old = PAIRS[source]
    paths, files = Counter(), set()
    bare, mirror, payloads = defaultdict(set), defaultdict(set), set()
    for target in (source, source ^ 3):
        ref = build(root/str(target)/"ref", group["heldout"], seed, "distinct", 4, PAIRS[target])
        task = environment(root/str(target)/"case", ref, PAIRS[target], *options)
        inputs = sorted(f["file"]["sha256"] for family in task.families.values() for f in family.values())
        hashes = products(task, old)
        labels = {edit_mask(old, pair): k for k, pair in enumerate(PAIRS)}
        files.add(canonical([inputs, {k: labels[v] for k, v in hashes.items()}]))
        graph = EmptyGraph(menu, old, edit_mask(old, PAIRS[target]))
        paths.update(replay(task, graph, old, hashes, target))
        graph.distance.cache_clear()
        for reverse in (False, True):
            keys = examples(source, reverse)
            facts = [footprint(bank[j]) for j in keys]
            if compose(facts, task.catalog["current_view_contract"]) != PAIRS[target] or target in keys:
                raise ValueError("Missing or directly supplied solution")
            for note, enabled in product((None, f"synthetic-{owner}"), (False, True)):
                req = presentation(task, "formal-3801", facts, note)
                wire = outline(req, enabled).wire_bytes()
                scene, twin = normalized(wire, facts, note, enabled)
                bare[target, reverse].add(scene)
                mirror[reverse].add(twin)
                payloads.add(digest(wire))
    if (len(files) != 1 or len(payloads) != 16 or len(bare) != 4 or len(mirror) != 2
            or any(len(v) != 1 for v in (*bare.values(), *mirror.values()))):
        raise ValueError("Failed same-input or same-product control")
    return paths, payloads, owner


def diagnostics(learning, plan):
    check_plan(plan)
    pool = records(learning)
    panels = plan["schedule"]
    banks = [witnesses(pool, g["sources"]) for g in panels]
    if any(word in " ".join(CHECKLIST).lower() for word in METHODS+ORDER):
        raise ValueError("Checklist leaks concrete names")
    stats, owners, payloads = Counter(), set(), set()
    with TemporaryDirectory() as tmp:
        for i, group in enumerate(panels):
            donor = group["donor"]-1
            if set(group["sources"]) & set(panels[donor]["sources"]):
                raise ValueError("Donor overlap")
            for width in WIDTHS:
                source = cell(i, width, range(4))
                folder = Path(tmp)/str(i)/str(width)
                paths, wires, h = screen(folder, group, width, banks[donor], source)
                stats.update(paths)
                owners.add(h)
                payloads.update(wires)
    if (len(owners), len(payloads), len(layouts()), stats) != (16, 256, 12, dict(delivered=256, rejected=768)):
        raise ValueError("Incomplete controls")
    limit = {str(losses): next((g for g in range(losses+1, 33-losses)
                               if sign_tail(g, losses) <= .05), None) for losses in range(17)}
    return dict(fixture_only=True, new_draws=0, model_calls=0, original_design=digest(canonical(plan)),
                width_assignment="identity permutation fixture", authors=len(owners), paired_goals=16,
                scenes=32, both_display_orders_checked=True, synthetic_payloads=len(payloads),
                balanced_templates=len(layouts()), graph_file_checks=dict(stats),
                minimum_gains_by_losses=limit, checklist=list(CHECKLIST))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("learning", type=Path)
    parser.add_argument("layout", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, diagnostics(args.learning, load(args.layout)))
