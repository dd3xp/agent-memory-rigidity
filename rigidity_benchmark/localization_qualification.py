"""Regenerate v15's population and assignment audit from public parent files offline."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from research.build_reuse import canonical, digest
from .localization_design import CALL_CAP, MESSAGES, SITES, STUDY, public_plan
from .runner import save


def describe(plan):
    rows = plan["schedule"]
    if len(rows) != SITES or len({r["folder"] for r in rows}) != SITES:
        raise ValueError("Repeated or missing site")
    slots = [item["slot"] for r in rows for item in r["sequence"]]
    if slots != [f"formal-{k:04d}" for k in range(1, CALL_CAP+1)]:
        raise ValueError("Noncontiguous decisions")
    order_counts = {"keep": Counter(), "withdraw": Counter()}
    for row in rows:
        sequence = row["sequence"]
        for arm in order_counts:
            indices = [i for i, x in enumerate(sequence) if x["note"] == arm]
            if indices not in ([0, 1], [2, 3]) or {sequence[i]["notice"] for i in indices} != set(MESSAGES):
                raise ValueError("Not a randomized pair within note visibility")
            order_counts[arm][sequence[indices[0]]["notice"]] += 1
    def counts(field):
        return dict(Counter(str(row[field]) for row in rows))
    return dict(study=STUDY, offline=True, model_calls=0, parent_assignments=84,
                eligible=SITES, original_notes=12, represented_notes=len({r["note_sha256"] for r in rows}),
                prior_contexts_restored=len({r["context_sha256"] for r in rows}),
                current=counts("current"), block=counts("block"), panel=counts("panel"),
                workspace_count=counts("level"), method=counts("method"), remaining=counts("actions_left"),
                same_method_repair_verified=SITES, first_feedback=order_counts,
                first_visibility=dict(Counter(r["sequence"][0]["note"] for r in rows)),
                characters={tag: len(msg) for tag, msg in MESSAGES.items()},
                decision_cap=len(slots), plan_sha256=digest(canonical(plan)+b"\n"))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("prior", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    schedule = public_plan(args.prior)
    qualification = describe(schedule)
    args.output.mkdir(parents=True, exist_ok=False)
    save(args.output/"plan.json", schedule)
    save(args.output/"qualification.json", qualification)
