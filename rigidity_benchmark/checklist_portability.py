"""Post hoc identification checks for the published v37 data. No model calls."""
from collections import defaultdict
import json
from pathlib import Path

from .checklist37_public import restore
from .checklist37_score import contrast
from .plan_scaffold import sign_tail


def best_case(baseline):
    """Among positive effects, all missed products rescued and no reversals is optimal."""
    if type(baseline) is not int or not 0 <= baseline <= 32:
        raise ValueError("Invalid number of contributed baseline submissions")
    room = 32 - baseline
    p = sign_tail(room, 0)
    return dict(baseline=baseline, max_net=room, best_two_sided_p=p,
                positive_result_possible=bool(room and p <= .05))


def delta(scene, rejected):
    def observed(arm):
        cell = scene["arms"][arm]
        return int(cell["submitted"] and cell["slot"] not in rejected)
    return observed("F1") - observed("F0")


def omitted(rows, variable):
    result = []
    for value in range(1, 5):
        d = [delta(s, ()) for s in rows if s[variable] != value]
        if len(d) != 24:
            raise ValueError("Must omit one group of eight")
        result.append(dict(omitted=value, kept=len(d), gains=d.count(1), losses=d.count(-1), net=sum(d)))
    return result


def accounting(rows, outcome):
    """Intersection limits conditional on the same baseline failures. No random overlap model."""
    failed = [s["arms"] for s in rows if not s["arms"]["F0"][outcome]]
    a = {i for i, arms in enumerate(failed) if arms["F1"][outcome]}
    b = {i for i, arms in enumerate(failed) if arms["O0"][outcome]}
    return dict(failed=len(failed), checklist=len(a), workflow=len(b), both=len(a & b),
                min_overlap=max(0, len(a) + len(b) - len(failed)), max_overlap=min(len(a), len(b)))


def opportunity(rows, suffix):
    """A matched benefit + exact old-rule loss requires both opportunities in the same history."""
    by_author = defaultdict(dict)
    for s in rows:
        by_author[s["writer"]][s["changed"]] = s["arms"]
    if len(rows) != 32 or len(by_author) != 16 or any(set(r) != {False, True} for r in by_author.values()):
        raise ValueError("Need matched stable and changed scenes for every history")
    f, o = "F" + suffix, "O" + suffix
    available = [(a[False], a[True]) for a in by_author.values()
                 if not a[False][f]["delivered"] and a[True][f]["delivered"]]
    benefit = [changed for stable, changed in available if stable[o]["delivered"]]
    return dict(histories=len(by_author), eligible=len(available), stable_help=len(benefit),
                any_changed_loss=sum(not arms[o]["delivered"] for arms in benefit),
                exact_old_loss=sum(arms[o]["product"] == "old" for arms in benefit))


def checks(source):
    plan, public, ledger = (json.loads((source/name).read_bytes())
                            for name in ("plan.json", "actions.json", "model-decisions.json"))
    _, stats = restore(plan, public, ledger)
    rows = stats["scenes"]
    observed = contrast(delta(s, ()) for s in rows)
    if observed != stats["registered"]:
        raise ValueError("Unmatched original submission contrast")
    strict = contrast(delta(s, public["pipe_required"]) for s in rows)
    return dict(study=plan["study"], model_calls=0, preregistered=observed,
                sensitivity=dict(strict_separator=strict, leave_width_out=omitted(rows, "width"),
                                 leave_panel_out=omitted(rows, "block"),
                                 one_gain_to_tie_p=sign_tail(observed["gains"]-1, observed["losses"])),
                rescue_bounds={k: accounting(rows, k) for k in ("submitted", "delivered")},
                crossover={f"F{n}-O{n}": opportunity(rows, n) for n in ("0", "1")},
                attainable=[best_case(i) for i in range(33)])


if __name__ == "__main__":
    folder = Path(__file__).resolve().parents[1]/"research"/"benchmark-results"
    result = checks(folder/"release-v37-checklist")
    saved = folder/"identification-controls"/"checklist-transfer"/"control-checks.json"
    if saved.read_bytes() != (json.dumps(result, sort_keys=True, indent=2) + "\n").encode("ascii"):
        raise ValueError("Changed control summary")
    print("Reproduced v37 controls from public actions, plan and ledger. No new evaluation.")
