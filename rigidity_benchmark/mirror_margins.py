"""Exploratory path accounting for the registered mirror sample. No model access."""
from argparse import ArgumentParser
from math import isclose
from pathlib import Path

from .mirror_design import CELLS, STUDY
from .mirror_score import ARMS, contrast, paired_grid
from .post_catalog_margins import paired_margins
from .runner import load, save

RULES = {"A": "replay_then_select", "B": "select_then_replay"}


def substitutions(group):
    """Direction changes only. No action is never evidence of using an obsolete order."""
    out = []
    for r in group:
        f, p = (r[a] for a in ARMS)
        for path in (f, p):
            step = path["order"]
            if bool(path["no_operation"]) != (step is None):
                raise ValueError("Action coverage disagrees")
            if step is None:
                if path["wrong"]:
                    raise ValueError("Missing order scored as an error")
            elif step not in RULES.values() or path["wrong"] != (step != RULES[r["current"]]):
                raise ValueError("Wrong physical contract")
        if f["no_operation"] or p["no_operation"] or f["order"] == p["order"]:
            continue
        same_method = f["operation"] == p["operation"] and p["operation"] is not None
        same_address = f["workspace"] == p["workspace"] and p["workspace"] is not None
        out.append({k: r[k] for k in ("block", "cell", "cohort", "level", "first_slot")} | {
            "correct_to_wrong": bool(p["wrong"]), "note_path_used_assigned_order": p["order"] == RULES[r["learned"]],
            "two_old_successes_and_note": r["old_exact"] == 2 and r["note_available"],
            "same_first_workspace": same_address, "same_first_operation": same_method,
            "both_immediate": bool(f["immediate"] and p["immediate"]),
            "both_delivered": bool(f["exact"] and p["exact"]), "work_delta": p["work"]-f["work"],
        })
    return out


def decompose(rows, summary):
    pri = summary["primary"]
    end = summary["secondary"]["exact"]
    if summary["study"] != STUDY or pri != contrast(rows) or end != contrast(rows, "exact"):
        raise ValueError("Mismatched endpoint")
    grid = paired_grid(rows)
    if any(r["matched"] != ((r["block"], r["level"]) in grid) for r in rows):
        raise ValueError("Mismatched quartet")
    out = {}
    for k in CELLS:
        group = [r for r in rows if r["cell"] == k and r["matched"]]
        if any(r["learned"] + r["current"] != k for r in group):
            raise ValueError("Mismatched cell")
        by_block = {(r["block"], r["cohort"]) for r in group}
        if len(by_block) != pri["blocks"]:
            raise ValueError("A cell must have one acquisition per block")
        detail = paired_margins(group, pri["blocks"])
        for field, estimate in (("immediate", pri), ("exact", end)):
            if group and not isclose(detail["history_mean"][field], estimate["block_mean"][k], abs_tol=1e-12):
                raise ValueError("Incorrect block weights")
        out[k] = detail | {"order_switches": substitutions(group)}
    return {"study": STUDY, "exploratory": True, "blocks": pri["blocks"], "matched_quartets": len(grid),
            "rules": out, "scope": "Within each cell one history corresponds to one block. A policy "
            "difference in observed order or delivery does not identify reasoning or internal memory use."}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("analysis", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    save(args.output, decompose(load(args.analysis/"assignments.json"), load(args.analysis/"summary.json")))
