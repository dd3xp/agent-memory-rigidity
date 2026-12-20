"""Keep actions fixed and test whether a change of reference can create a switch."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from .availability_public import restore
from .incumbent_control import equal_menu
from .method_and_order import audit
from .runner import load, save
from .selective_graph import METHODS


def score(method, product, reference):
    """The original learning method is fixed. The displayed producer is arbitrary."""
    if reference not in METHODS or method not in (*METHODS, "none"):
        raise ValueError("Unknown method or reference")
    if product not in ("correct", "old", "other", "unsubmitted"):
        raise ValueError("Unknown product")
    if (method == "none") != (product == "unsubmitted"):
        raise ValueError("Require actual submission for a final method")
    submitted = method != "none"
    relative = submitted and method != reference
    fixed = submitted and method != METHODS[0]
    return dict(relative=relative, fixed=fixed, relative_old=relative and product == "old",
                fixed_old=fixed and product == "old")


def compare(rows):
    totals = Counter()
    for method, product, alternative in rows:
        if alternative == METHODS[0]:
            raise ValueError("References must differ")
        old = score(method, product, METHODS[0])
        alt = score(method, product, alternative)
        totals["n"] += 1
        totals["submitted"] += int(method != "none")
        for k in old:
            totals[k+"_original"] += int(old[k])
            totals[k+"_alternative"] += int(alt[k])
            totals[k+"_flips"] += int(old[k] != alt[k])
    return dict(totals)


def placebo(folder):
    plan = load(folder/"plan.json")
    groups = {g["name"]: g for g in plan["schedule"]}
    rows = {"facts_expired": [], "note_expired": []}
    for r in audit(folder, restore)["records"]:
        if r["goal"] == "neither" or r["arm"] not in rows:
            continue
        g = groups[r["group"]]
        seed = plan["acquisition"][g["owner"]-1]["menu_seed"]
        options = equal_menu(seed, g)
        alt = options[g["alternative"]][0]
        if r["method"] != "none" and r["method"] not in {m[0] for m in options.values()}:
            raise ValueError("Wrong final method for menu")
        rows[r["arm"]].append((r["method"], r["product"], alt))
    if len(rows["facts_expired"]) != len(rows["note_expired"]):
        raise ValueError("Unmatched decisions")
    return dict(study=plan["study"], model_calls=0, hypothetical_relabel_only=True,
                widths=[2, 3, 4], changed=True, expired=True,
                all=compare(rows["facts_expired"] + rows["note_expired"]),
                by_arm={k: compare(v) for k, v in rows.items()})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, placebo(args.folder))
