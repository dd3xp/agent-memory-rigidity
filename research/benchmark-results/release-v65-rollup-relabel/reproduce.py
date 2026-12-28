"""Recompute both Chinese tables and check three v65 aggregate files offline."""

import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))

from rigidity_benchmark.rollup_cue_cost_bounds import render as bounds
from rigidity_benchmark.rollup_cue_public import verify_summary
from rigidity_benchmark.rollup_cue_report import charges, render


def load(path):
    return json.loads(path.read_bytes())


def check_letter_pairs(summary):
    """This release permits exact recovery of procedure-only margins.

    The lead over facts accounts for *every* costly delivery. Thus none
    can be hidden among ties or unpaired answers. This need not hold for
    a different sample. Do not extrapolate the rule to the other arms.
    """
    pair = charges(summary, "procedure_vs_facts")
    arm = summary["science"]["arms"]["procedure"]
    rows = {}
    for price in ("original", "repriced"):
        by_pointer = [pair[k][price]["higher"] for k in
                      ("neither_costly", "row_costly", "letter_costly", "both_costly")]
        if arm[price]["delivered"] != 128 or sum(by_pointer) != arm[price]["expensive"]:
            raise ValueError("Cannot read absolute procedure costs from the paired margins")
        rows[price] = by_pointer
    if rows != {"original": [0, 0, 6, 5], "repriced": [0, 0, 8, 11]}:
        raise ValueError("Mismatch in the reported letter-by-position counts")
    # At a fixed price and row order, exactly one of the two names
    # makes the old seven-field assignment expensive. Every cheap-pointer
    # choice was cheap. A costly delivery on the other end therefore
    # repeats exactly the same assignment, exchanging which roles it serves.
    repeats = sum(sum(row[2:]) for row in rows.values())
    observed = summary["edges"]["procedure_vs_facts"]["axes"]["name"]["observed"]
    if repeats != 30 or observed["only_focus"] + observed["both_flip"] != repeats:
        raise ValueError("Unexpected role switches for this release")


def tables(folder, parent):
    summary = load(folder / "summary.json")
    verify_summary(summary)
    check_letter_pairs(summary)
    baseline = load(parent / "main-aggregates.json")
    if baseline["synthetic"] is not False or baseline["study"] != "release-v64-awm-main":
        raise ValueError("Expected v64 main aggregates")
    reference = baseline["models"]["gemini-3.5-flash-lite"]
    main = render(summary, load(folder / "retest.json"), load(folder / "transitions.json"),
                  reference, synthetic=False)
    return {"TABLES.zh-CN.md": main, "ADJACENT.zh-CN.md": bounds(summary)}


if __name__ == "__main__":
    for name, expected in tables(HERE, HERE.parent / "release-v64-awm-main").items():
        if (HERE / name).read_text(encoding="utf8") != expected:
            raise ValueError("Aggregate table mismatch for " + name)
    print("v65: both tables agree with the anonymous release and the v64 reference.")
