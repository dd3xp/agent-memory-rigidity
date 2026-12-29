"""Within-job note changes versus reanswers, using v48 anonymous margins."""
from itertools import product
import json
import runpy

from research.paper.delivery_tradeoff import RESULTS, require
from rigidity_benchmark.crossed48_diagnostic import signed

TRANSFER = RESULTS / "identification-controls" / "note-transfer" / "transfer.py"
PUBLIC = RESULTS / "release-v48-crossed-notes"
WIDTHS = ("8", "16")


def edges(a, b):
    """Counts of same-note and cross-note edges disagreeing on A, out of 2 and 4."""
    require(all(type(x) is int and 0 <= x <= 2 for x in (a, b)))
    return a * (2 - a) + b * (2 - b), a * (2 - b) + b * (2 - a)


def measure(cells):
    # One cell per practice block and width. Two jobs per block, both
    # answered twice with each of the two procedures, on the same facts.
    require(len(cells) > 0)
    same = cross = 0
    for a, b, c, d in cells:
        for x, y in ((a, c), (b, d)):
            s, t = edges(x, y)
            same += s
            cross += t
    return dict(same_note=[same, 4 * len(cells)], different_notes=[cross, 8 * len(cells)],
                gap=[cross - 2 * same, 8 * len(cells)])


def full_blocks(pairs, exclude=()):
    return {w: measure([pair[i] for k, pair in enumerate(pairs) if k not in exclude])
            for i, w in enumerate(WIDTHS)}


def verify_exclusions(pairs, dropped, work):
    """Locate *types* of blocks the two exceptional 16-solution answers can affect.

    The v48 margins have one rejected submission, and one delivered non-A
    above the minimum by 4. The complete jobs carry all 76 extra cost, so
    the job with the rejection has no A or other excess-cost delivery.
    """
    delta = [12 * (sum(high) - sum(low)) for low, high in pairs]
    possible = set()
    for miss, other in product(dropped, range(len(pairs))):
        a, b, c, d = pairs[miss][1]
        if (a + c) and (b + d):
            continue
        if sum(pairs[other][1]) >= (4 if miss == other else 8):
            continue
        costs = [x + 4 * (i == other) for i, x in enumerate(delta) if i != miss]
        if signed(costs) == work:
            possible.add((miss, other))
    require(possible and {m for m, _ in possible} == set(dropped))
    # Check the conclusion for every placement, then omit any such pair.
    require(all(m != o and all(not sum(c) for i in (m, o) for c in pairs[i])
                for m, o in possible))
    return min(possible)


def summary(pairs, dropped, work):
    # The one block with a perfect separation on both matched jobs at 16.
    peak = [i for i, (_, (a, b, c, d)) in enumerate(pairs) if (a - c) * (b - d) == 4]
    require(len(peak) == 1)
    omit = verify_exclusions(pairs, dropped, work)
    return dict(all_blocks=full_blocks(pairs),
                without_perfect_contrast=full_blocks(pairs, peak),
                both_widths_only_endpoints=full_blocks(pairs, omit),
                endpoints_without_perfect_contrast=full_blocks(pairs, (*omit, *peak)))


def calculate():
    counts = json.loads((PUBLIC / "counts.json").read_bytes())
    diagnostic = json.loads((PUBLIC / "diagnostic.json").read_bytes())
    enrolled = counts["enrollment"]
    require(enrolled["old_wins_by_writer"] == [0, 0, 20])
    require(enrolled["blocks_unequal_old_feedback"] == 0)
    require(enrolled["distinct"] == enrolled["admitted"] == 10)
    rows = [counts["distinct"]["repriced_" + w] for w in WIDTHS]
    require(all(r["duplicate_cells"] == 40 and not r["workflow"]["absent"] for r in rows))
    work = diagnostic["distinct_width_contrasts"]["repriced"]["complete_block_work"]
    # The public enumerator checks coverage, costs, duplicate counts,
    # both cross-job contrasts, signs, and leave-one-block-out summaries.
    compatible = runpy.run_path(str(TRANSFER))["compatible"]
    result = None
    for pairs, omitted in compatible(counts, diagnostic):
        current = summary(pairs, omitted, work)
        require(result is None or current == result)
        result = current
    require(result is not None)
    for width, row in zip(WIDTHS, rows, strict=True):
        require(result["all_blocks"][width]["same_note"][0] == row["discordant_cells"])
    return dict(study=counts["study"], blocks=enrolled["distinct"],
                repriced_workflow_old=[r["workflow"]["old"] for r in rows],
                disagreements=result)


if __name__ == "__main__":
    print(json.dumps(calculate(), indent=2, sort_keys=True))
