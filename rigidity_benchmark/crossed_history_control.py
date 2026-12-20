"""Offline design control for crossing memory source with the same present task.

A zero-call fixture, not a registration or a live assignment. Simulated learning
uses separate inputs. Only the transfer scene is shared within each history pair.
"""
from argparse import ArgumentParser
from collections import Counter
import json
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .diversity_check import scripted
from .diversity_design import BODY_BOUND, aliases
from .diversity_learning import learn
from .diversity_state import environment, presentation, sites
from .rebuild_state import measure, products
from .runner import save
from .selective_graph import METHODS
from .split_control import edit_mask
from .split_learning import Lesson, _inputs, _reserve, _witness
from .split_release import PAIRS, build

FIXTURE_SEED = 27040100
EDGES = ((0, 2), (1, 3), (0, 1), (2, 3))


def layout_seed(start, previous, rank):
    for seed in range(start, start+5000):
        options = aliases(seed, 4)
        names = sorted(options.values())
        if names[rank] == options[METHODS[0]] and not previous.intersection(names):
            return seed
    raise ValueError("No disjoint four-entry catalog")


def presentations(left, right):
    yield "none", [], None
    for label, record in zip(("first", "second"), (left, right), strict=True):
        for kind in ("facts", "note", "combined"):
            yield (label+"_"+kind, record["facts"] if kind != "note" else [],
                   record["note"] if kind != "facts" else None)


def check_inputs(task, pair, offset):
    masks, payloads, sizes = set(), set(), []
    for i, (name, facts, note) in enumerate(presentations(*pair)):
        req = presentation(task, f"formal-{offset+i:04}", facts, note)
        wire = req.wire_bytes()
        payloads.add(digest(wire))
        sizes.append(len(wire))
        body = json.loads(wire)
        part = body["contents"][0]["parts"][0]
        view = json.loads(part["text"])
        if (canonical(view.pop("historical_facts")) != canonical(facts)
                or view.pop("saved_experience", None) != note or len(wire) > BODY_BOUND):
            raise ValueError("Visible history mismatch")
        part["text"] = canonical(view).decode("utf8")
        masks.add(digest(canonical(body)))
    if len(masks) != 1 or len(payloads) != 7:
        raise ValueError("Unequal scenario or indistinguishable fixture exposure")
    return max(sizes)


def check_routes(task, menu, old, target):
    hashes = products(task, old)
    other = next(k for k, v in menu.items() if v[2] == "alternative")
    good, stale = 0, 0
    for name, files in task.families.items():
        method = menu[name][0]
        for sequence in (list(files), list(files)[::-1]):
            for order in PAIRS:
                commands = ["read "+k for k in sequence]+[" ".join((method, *order)), "publish"]
                result = measure(task, old, other, "execute", commands, hashes)
                if (result["work"] != 12288 or result["delivered"] != (order == target)
                        or result["submitted"] != edit_mask(old, order)):
                    raise ValueError("Order or cost depends on the workspace")
                good += int(result["delivered"])
                stale += int(order == old and not result["delivered"])
    if good != 8 or stale != 8:
        raise ValueError("Missing equal-cost route or incompatible product witness")
    return hashes



def outcome_controls(entries):
    """The wrong product of interest must have the same identity in both decisions."""
    scenarios = [(cell["matched_order"], cell["stale_order"]) for cell in entries]
    if not scenarios or any(a == b or a not in range(4) or b not in range(4) for a, b in scenarios):
        raise ValueError("Invalid mirrored scene")

    def copied_wrong(candidate, source, target):
        return int(candidate == source and candidate != target)

    def score(respond):
        shared, arm_relative = 0, 0
        for target, wrong in scenarios:
            x, y = respond(target, target), respond(target, wrong)
            if x not in (0, 1, 2, 3, None) or y not in (0, 1, 2, 3, None):
                raise ValueError("Expected an absolute recipe index or no product")
            shared += int(y == wrong) - int(x == wrong)
            arm_relative += copied_wrong(y, wrong, target) - copied_wrong(x, target, target)
        return shared, arm_relative

    policies = Counter()
    for table in product((0, 1, 2, 3, None), repeat=4):
        shared, own = score(lambda target, source: table[target])
        if shared != 0:
            raise ValueError("Asymmetric score on identical decisions")
        policies[str(own)] += 1
    return dict(ignoring_source=sum(policies.values()), common_reference_nonzero=0,
                own_reference_histogram=dict(policies),
                constants=[list(score(lambda target, source: i)) for i in range(4)],
                copy_source=list(score(lambda target, source: source)),
                follow_catalog=list(score(lambda target, source: target)),
                no_product=list(score(lambda target, source: None)))

def qualify():
    seen, total, entries = set(), Counter(), []
    with TemporaryDirectory() as tmp:
        for idx, edge in enumerate(EDGES):
            folder = Path(tmp)/str(idx)
            seed = FIXTURE_SEED+idx*8
            previous, records = set(), []
            for j, contract in enumerate(edge):
                old = (seed+2*j, seed+2*j+1)
                lesson = Lesson(2*idx+j+1, old, PAIRS[contract])
                history, calls = learn(folder/f"source-{j}", lesson, scripted)
                if (len(calls) != 3 or not history["note"] or len(_witness(history["facts"])) != 2
                        or any(a["status"] != "fixture" for c in calls for a in c["physical_attempts"])):
                    raise ValueError("Expected two scripted deliveries and one fixture workflow")
                for k, stamps in zip(old, history["inputs"], strict=True):
                    _reserve(seen, stamps)
                    previous.update(aliases(k+37, 1).values())
                records.append(history)
                total["scripted_learning_slots"] += len(calls)

            key = layout_seed(FIXTURE_SEED+10000*(idx+1), previous, idx)
            holder, invariant = None, {}
            for j, order in enumerate(edge):
                current, stale = PAIRS[order], PAIRS[edge[1-j]]
                ref = build(folder/f"ref-{j}", seed+4, key, "distinct", 4, current)
                for width in range(1, 5):
                    turn = idx % 3 if width != 1 else 0
                    menu = sites(key, width, turn)
                    task = environment(folder/f"{j}-{width}", ref, current, key, width, turn)
                    stamps = _inputs(task)
                    if holder is None:
                        holder = stamps
                        _reserve(seen, stamps)
                    if holder != stamps:
                        raise ValueError("Different episode files across the mirror")
                    hashes = check_routes(task, menu, stale, current)
                    if len(hashes) != 4 or edit_mask(stale, current) not in ("east", "west"):
                        raise ValueError("Not a single-stream reversal")
                    files = {k: v["file"]["sha256"] for values in task.families.values() for k, v in values.items()}
                    blank = presentation(task, "formal-0025", [], None).content
                    blank["current_catalog"].pop("current_view_contract")
                    identity = digest(canonical([files, blank, sorted(hashes)]))
                    if invariant.setdefault(width, identity) != identity:
                        raise ValueError("Target reversal changed facts beyond the two current rules")
                    largest = check_inputs(task, records, 25+total["heldout_slots"])
                    entries.append(dict(pair=idx+1, width=width, matched_order=order, stale_order=edge[1-j],
                                        switch=edit_mask(stale, current), anchor_rank=idx+1,
                                        max_fixture_bytes=largest, immutable_scene_sha256=identity))
                    total.update(shared_tasks=1, heldout_slots=7, no_history_slots=1,
                                 equal_cost_routes=8, checked_order_variants=32)
    if total["heldout_slots"] != 224 or len(seen) != 40:
        raise ValueError("Four common file sets, sixteen old tasks and one shared control per scene required")
    return dict(offline=True, model_calls=0, registered=False, totals=dict(total), scenes=entries,
                old_files=32, new_anchor_files=8, outcome_controls=outcome_controls(entries))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, qualify())
