"""Exploratory, descriptive audit of both processing orders in paired v26 products."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from itertools import product
from pathlib import Path

from .runner import load, save

GOALS = ("neither", "east", "west", "both")
SIDES = ("east", "west")
VIEWS = ("facts", "note")


def bits(edit):
    if edit not in GOALS:
        raise ValueError("Expected a two-order product")
    return (edit in ("east", "both"), edit in ("west", "both"))


def profile(products, side):
    """Observe one stream at the four goals. Missing products never imply copying."""
    if set(products) != set(GOALS) or side not in SIDES:
        raise ValueError("Expected one complete design quartet and a stream name")
    index = SIDES.index(side)
    sequence = tuple(bits(products[g])[index] if products[g] is not None else None for g in GOALS)
    if None in sequence:
        return "incomplete"
    patterns = {(False,)*4: "old", (True,)*4: "inverted",
                tuple(bits(g)[index] for g in GOALS): "matched",
                tuple(bits(g)[1-index] for g in GOALS): "other"}
    return patterns.get(sequence, "mixed")


def summarize_cells(cells):
    counts = Counter()
    for (owner, width, goal), response in cells.items():
        for idx, needed in enumerate(bits(goal)):
            counts["needs_edit" if needed else "needs_keep"] += 1
            if response is None:
                counts["missing_edit" if needed else "missing_keep"] += 1
            elif bits(response)[idx] == needed:
                counts["edited" if needed else "kept"] += 1
            else:
                counts["missed_edit" if needed else "unneeded_edit"] += 1
    return {k: counts[k] for k in ("needs_edit", "edited", "missed_edit", "missing_edit",
                                  "needs_keep", "kept", "unneeded_edit", "missing_keep")}


def pair_routes(pairs):
    out = Counter()
    for pair in pairs:
        f, w = (pair[v] for v in VIEWS)
        if f["submitted"] is None or w["submitted"] is None:
            out["unpublished_in_one_or_both"] += 1
            continue
        method = "same" if f["final_method"] == w["final_method"] else "different"
        recipe = "same" if f["submitted"] == w["submitted"] else "different"
        out[f"{method}_method_{recipe}_orders"] += 1
        if f["delivered"] and w["obsolete"]:
            out[f"accepted_to_obsolete_{method}_method"] += 1
        if f["obsolete"] and w["delivered"]:
            out[f"obsolete_to_accepted_{method}_method"] += 1
    return dict(out)


def derive(scores):
    cells = {v: {} for v in VIEWS}
    owners = set()
    for label in ("changed", "stable"):
        for pair in scores[label]:
            key = (owner, width, goal) = pair["owner"], pair["width"], pair["goal"]
            if (key in cells["facts"] or (goal == "neither") != (label == "stable")
                    or width not in (1, 2, 3, 4) or goal not in GOALS):
                raise ValueError("Incorrectly assigned study cell")
            owners.add(owner)
            for view in VIEWS:
                event = pair[view]
                result = event["submitted"]
                if ((result is not None and result not in GOALS)
                        or bool(event["final_method"]) != (result is not None)
                        or event["delivered"] is not (goal == result)
                        or event["obsolete"] is not (goal != "neither" and result == "neither")):
                    raise ValueError("Invalid product")
                cells[view][key] = result
    if len(owners) != scores["eligible"] or len(cells["facts"]) != 16*len(owners):
        raise ValueError("Missing history, width or goal")
    contrasts = Counter()
    rows = []
    by_view = defaultdict(Counter)
    for owner, width, side in product(sorted(owners), range(1, 5), SIDES):
        row = dict(owner=owner, width=width, stream=side)
        for v in VIEWS:
            row[v] = profile({g: cells[v][owner, width, g] for g in GOALS}, side)
            by_view[v][row[v]] += 1
        contrasts[row["facts"]+"|"+row["note"]] += 1
        rows.append(row)
    totals = {v: summarize_cells(cells[v]) for v in VIEWS}
    return dict(eligible=len(owners), stream_cells=totals, profiles=dict(by_view),
                transitions=dict(contrasts), quartets=rows, changed_pairs=pair_routes(scores["changed"]))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("scores", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, derive(load(args.scores)))
