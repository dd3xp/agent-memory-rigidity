"""Supplementary within-goal delivery counts for the frozen v59 study.

Use the validated panels from relay59_score. Do not read or release text,
change either screen, or identify the two presentations as sequential trials.
The consistency checks also run on grouped files alone.
"""

import json
from pathlib import Path


ARMS = ("procedure", "facts")
MENUS = ("present", "absent")
DELIVERY = ("neither", "facts_only", "procedure_only", "both")


def check(test):
    if not test:
        raise ValueError("Inconsistent within-goal summary")


def blank(fields):
    return dict.fromkeys(fields, 0)


def paired(views):
    """Match the two rival variants of each changed goal within its own history."""
    check(2 <= len(views) <= 6)
    transitions = {a: blank(("neither", "absent_only", "present_only", "both")) for a in ARMS}
    opposite = {key: {a: blank(DELIVERY) for a in ARMS} for key in MENUS}
    count = 0
    for _, role, choices in views:
        for goal in {0, 1, 2} - {role}:
            present = choices[goal, role]
            absent = choices[goal, 3-role-goal]
            count += 1
            for i, arm in enumerate(ARMS):
                peer = ARMS[1-i]
                on, off = present[arm]["delivered"], absent[arm]["delivered"]
                key = ("neither", "absent_only", "present_only", "both")[2*on + off]
                transitions[arm][key] += 1
                for source, here, there in (("present", present, absent), ("absent", absent, present)):
                    if here[arm]["obsolete"] and here[peer]["delivered"]:
                        j = 2*there["procedure"]["delivered"] + there["facts"]["delivered"]
                        opposite[source][arm][DELIVERY[j]] += 1
    return dict(changed_goals=count, delivery=transitions, opposite_menu_on_old_loss=opposite)


def validate_counts(row, keys):
    check(set(row) == set(keys) and all(type(x) is int and x >= 0 for x in row.values()))


def verify(base, matched):
    check(set(matched) == {"changed_goals", "delivery", "opposite_menu_on_old_loss"})
    size = matched["changed_goals"]
    check(type(size) is int and size == 2*base["admissions"] and 4 <= size <= 12)
    cells, change = base["cells"], matched["delivery"]
    groups = matched["opposite_menu_on_old_loss"]
    check(set(groups) == set(MENUS) and set(change) == set(ARMS))
    for a in ARMS:
        t = change[a]
        validate_counts(t, ("neither", "absent_only", "present_only", "both"))
        check(sum(t.values()) == size)
        for m in MENUS:
            check(t["both"] + t[m+"_only"] == cells[m][a]["delivered"])
    for m, other in (MENUS, MENUS[::-1]):
        row, alt = groups[m], cells[other]
        check(set(row) == set(ARMS))
        capacity = dict(neither=alt["neither"], both=alt["joint"],
                        facts_only=alt["facts"]["only"], procedure_only=alt["procedure"]["only"])
        for a, b in (ARMS, ARMS[::-1]):
            x = row[a]
            validate_counts(x, DELIVERY)
            check(sum(x.values()) == cells[m][a]["old_vs_success"])
            # At the source the obsolete arm failed and its peer succeeded.
            check(x["both"] + x[a+"_only"] <= change[a][other+"_only"])
            check(x["neither"] + x[b+"_only"] <= change[a]["neither"])
            check(x["both"] + x[b+"_only"] <= change[b]["both"])
            check(x["neither"] + x[a+"_only"] <= change[b][m+"_only"])
        check(all(sum(row[a][k] for a in ARMS) <= capacity[k] for k in DELIVERY))


if __name__ == "__main__":
    root = Path(__file__).parent
    verify(json.loads((root/"aggregates.json").read_bytes()), json.loads((root/"paired-delivery.json").read_bytes()))
    print("Within-goal delivery totals agree with grouped results.")
