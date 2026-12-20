"""Offline sensitivity of exact delivery to which updates change the final view.

Reorder existing rows within an identity. Keep the visible timeline, row multiset,
menu, price and terminal policy fixed. Only the strict layout was used by a model.
"""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from itertools import permutations
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .competing_design import VIEWS
from .competing_public import restore
from .diversity_state import environment, presentation
from .record_semantics import materialize
from .route_breadth import fork
from .runner import load, save
from .semantic_design import CATALOG_FEE, read_packet, write_packet
from .split_control import edit_mask
from .split_release import PACKET_BYTES, PAIRS, STREAMS, SplitRelease, build
from .split_tools import menu
from .strategy_lab import MINIMUM, representations

# Bits denote a stream on which both orders give exactly the same output.
CASES = ("strict", "west_free", "east_free", "both_free")


def commute(base, events):
    """Move each identity's hidden suffix before its visible observations."""
    rows = list(base) + list(events)
    positions = defaultdict(list)
    for pos, row in enumerate(rows):
        positions[row["id"]].append(pos)
    result = rows.copy()
    for indices in positions.values():
        visible = [i for i in indices if rows[i]["visible"]]
        if visible and visible[-1] != indices[-1]:
            end = indices.index(visible[-1]) + 1
            for i, j in zip(indices, indices[end:] + indices[:end], strict=True):
                result[i] = rows[j]
    split = result[:len(base)], result[len(base):]
    expected = materialize(base, events, "visible_events")
    if ([r["id"] for r in rows] != [r["id"] for r in result]
            or Counter(map(canonical, rows)) != Counter(map(canonical, result))
            or materialize(*split, "visible_events") != expected
            or materialize(*split, "latest_state") != expected):
        raise ValueError("Changed row identity, visible projection or bag of events")
    return split


def equivalent(root, original, mask):
    """Construct actual files. Ordering changes, acceptance by exact bytes stays fixed."""
    if type(mask) is not int or not 0 <= mask < 4:
        raise ValueError("Invalid stream mask")
    catalog = read_packet(original.root, original.case["catalog"], compressed=True)
    packets = [read_packet(original.root, a["file"])
               for a in original.families[original.case["anchor"]].values()]
    fields = {key: packet[key] for packet in packets for key in packet}
    views, reference = {}, []
    for i, side in enumerate(STREAMS):
        rows = fields["base"][side], fields["events"][side]
        if materialize(*rows, "latest_state") == materialize(*rows, "visible_events"):
            raise ValueError("Expected a strict source layout")
        if mask & (2 >> i):
            rows = commute(*rows)
        views[side] = representations(*rows)
        reference.append(dict(stream=side, rows=materialize(*rows, catalog["current_view_contract"][side])))
    families = {}
    for item in menu(original):
        family = families[item["workspace"]] = {}
        for index, key in enumerate(item["artifacts"]):
            op = item["kind"]
            field, = views["east"][op][index]
            packet = {field: {s: views[s][op][index][field] for s in STREAMS}}
            file = write_packet(root, key, packet, PACKET_BYTES)
            if not mask and file != original.families[item["workspace"]][key]["file"]:
                raise ValueError("Strict source reconstruction failed")
            family[key] = {"coverage": [field], "file": file}
    receipt = write_packet(root, "catalog.gz", catalog, CATALOG_FEE, compressed=True)
    case = dict(original.case, target_sha256=digest(canonical(reference)), catalog=receipt)
    if receipt != original.case["catalog"] or (not mask and case != original.case):
        raise ValueError("Unexpected catalog or strict reference")
    return SplitRelease(root, {"variants": {"split": {"families": families}}}, case)


def verify(task, target, mask):
    """Enumerate the eight file-order paths and four candidate recipes on each."""
    outcomes = defaultdict(set)
    for item in menu(task):
        for order in permutations(item["artifacts"]):
            for i, pair in enumerate(PAIRS):
                run = fork(task)
                run.apply([["read", key] for key in order] + [[item["kind"], *pair], ["publish"]])
                if (run.actions_used != 5 or run.candidate is None
                        or run.artifact_bytes + run.operation_work != 2*MINIMUM
                        or run.published != ((target ^ i) & ~mask == 0)):
                    raise ValueError("Physical result or price differs from the stream mask")
                outcomes[i].add(digest(canonical(run.candidate)))
    if len(outcomes) != 4 or any(len(values) != 1 for values in outcomes.values()):
        raise ValueError("Methods disagree")
    for i in outcomes:
        for j in outcomes:
            if (outcomes[i] == outcomes[j]) != ((i ^ j) & ~mask == 0):
                raise ValueError("An output does not identify the expected class")
    return dict(recipes=2**mask.bit_count(), products=2**(2-mask.bit_count()),
                accepted_paths=8*2**mask.bit_count(), checked_paths=32)


def execute(task, row, target, mask):
    """Replay the one issued batch. Unavailable actions and no answers remain failures."""
    run = fork(task)
    path = run.apply([cmd.split() for cmd in row["commands"]]) if row["commands"] else []
    old = row["outcome"]
    final = bool(path and path[-1]["action"] == ["publish"] and run.candidate is not None)
    signed = PAIRS.index(tuple(run.recipe.split("|"))) ^ target if final else None
    if final and edit_mask(PAIRS[row["reference"]], PAIRS[signed ^ target]) != old["submitted"]:
        raise ValueError("Wrong original submission label")
    delivered = signed is not None and signed & ~mask == 0
    if (run.published != delivered or (signed == 0) != old["delivered"]
            or (signed is None) != (old["submitted"] is None)
            or run.artifact_bytes + run.operation_work != old["work"]
            or len(path) != len(old["path"])):
        raise ValueError("Frozen execution disagrees with physical delivery, work or submission")
    for e, step in zip(path, old["path"], strict=True):
        if (e["action"][0] != step["action"]
                or (e["status"] != step["status"] and e["action"] != ["publish"])):
            raise ValueError("Commands diverged before scoring")
    return dict(disagreement=signed, delivered=delivered, work=old["work"])


def check(source):
    plan = load(source/"plan.json")
    rows, _, _ = restore(plan, load(source/"actions.json"), load(source/"model-decisions.json"))
    entries = {g["name"]: g for g in plan["schedule"]}
    cells = defaultdict(dict)
    for row in rows:
        cells[row["group"], row["target"], row["width"], row["rotation"]][row["arm"]] = row
    results = {
        k: dict(views={v: Counter(delivered=0, unpublished=0, rescued=0, work=0) for v in VIEWS},
                paired={v: Counter(won=0, lost=0) for v in VIEWS if v != "none"})
        for k in CASES
    }
    if len(rows) != len(cells)*len(VIEWS):
        raise ValueError("Expected one terminal decision per position")
    records = []
    with TemporaryDirectory() as tmp:
        for n, ((group, target, width, rotation), cell) in enumerate(cells.items()):
            root = Path(tmp)/str(n)
            entry = entries[group]
            seed = entry["menu_seed"]
            ref = build(root/"base", entry["heldout"], seed, "distinct", 4, PAIRS[target])
            original = environment(root/"original", ref, PAIRS[target], seed, width, rotation)
            wire = presentation(original, "check", [], None).wire_bytes()
            for mask, case in enumerate(CASES):
                replica = equivalent(root/case/"base", ref, mask)
                x = environment(root/case/"test", replica, PAIRS[target], seed, width, rotation)
                if presentation(x, "check", [], None).wire_bytes() != wire or set(cell) != set(VIEWS):
                    raise ValueError("Changed agent observation or unpaired choice")
                checks = verify(x, target, mask)
                pair = {arm: execute(x, item, target, mask) for arm, item in cell.items()}
                base = pair["none"]["delivered"]
                for arm, answer in pair.items():
                    yes = answer["delivered"]
                    results[case]["views"][arm].update(
                        delivered=int(yes), unpublished=int(answer["disagreement"] is None),
                        rescued=int(yes and answer["disagreement"] != 0), work=answer["work"])
                    if arm != "none":
                        results[case]["paired"][arm].update(won=int(yes and not base), lost=int(base and not yes))
                records.append(dict(case=case, group=group, target=target, width=width, **checks, positions=pair))
    return dict(model_calls=0, fixed_batches=len(rows), scenes=len(cells),
                physical_checks=sum(r["checked_paths"] for r in records),
                interpretation="Fixed actions on alternative input files. Only strict outcomes were observed.",
                summary=results, records=records)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, check(args.source))
