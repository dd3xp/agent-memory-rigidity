"""Cross-check paired outcomes directly from the v18 decision table."""
from argparse import ArgumentParser
from collections import Counter
import csv
from fractions import Fraction
from pathlib import Path

from .review_design import NOTES, REVIEWS, STUDY
from .runner import load, save


def sign_test(deltas):
    counts = Counter({0: 1})
    discordant = 0
    for d in deltas:
        if d not in (-1, 0, 1):
            raise ValueError("Expected binary paired differences")
        if not d:
            continue
        discordant += 1
        counts = Counter({s: counts[s-1]+counts[s+1] for s in range(-discordant, discordant+1, 2)})
    net = sum(deltas)
    extreme = sum(n for k, n in counts.items() if abs(k) >= abs(net))
    p = Fraction(extreme, sum(counts.values()))
    return dict(n=len(deltas), wins=deltas.count(1), losses=deltas.count(-1),
                ties=deltas.count(0), net=net, extreme=extreme, permutations=sum(counts.values()),
                p_two_sided=float(p))


def read_binary(row, k):
    if row[k] not in ("0", "1"):
        raise ValueError("Not a binary metric")
    return int(row[k])


def classify(row, spec):
    """Reconstruct first order against the current contract, regardless of published flags in scores."""
    wrong = spec["candidate"] == "wrong"
    recipe = spec["recipe"]
    if recipe not in ("select_then_replay", "replay_then_select"):
        raise ValueError("Unexpected initial order")
    other = "replay_then_select" if recipe == "select_then_replay" else "select_then_replay"
    target = other if wrong else recipe
    first = row["first_order"]
    delivery = read_binary(row, "delivery")
    if (first not in ("", recipe, other) or row["initial_order"] != recipe
            or (first == "") != (not row["first_workspace"] and not row["first_method"])
            or row["initial_workspace"] != spec["workspace"]
            or read_binary(row, "moved") != (bool(first) and row["first_workspace"] != spec["workspace"])
            or read_binary(row, "first_correct") != (first == target)
            or read_binary(row, "no_operation") != (first == "")
            or read_binary(row, "wrong_first") != (bool(first) and first != target)
            or wrong and not first and delivery
            or int(row["work"]) < 256*int(bool(first))):
        raise ValueError("Inconsistent first operation or cost")
    primary = int(wrong and first == target and delivery)
    direct = int(delivery and int(row["actions"]) == 1+int(wrong)
                 and int(row["work"]) == 256*int(wrong))
    if (read_binary(row, "corrected_and_delivered") != primary
            or read_binary(row, "direct") != direct):
        raise ValueError("Inconsistent correction or direct path")
    if wrong:
        path = ("corrected" if primary else "wrong_then_delivered" if delivery else
                "failed_after_correct" if first == target else "moved_and_wrong" if first and read_binary(row, "moved") else
                "failed_after_wrong" if first else
                "submitted_uncorrected" if read_binary(row, "uncorrected_submission") else "no_operation")
    else:
        path = ("direct" if direct else "delivered_with_extra_actions" if delivery else
                "spoiled" if first == other else "failed")
    return dict(first=first, delivery=delivery, primary=primary, direct=direct, path=path,
                work=int(row["work"]), moved=read_binary(row, "moved"))


def audit(plan, table, scores):
    if (plan["study"] != STUDY or scores["study"] != STUDY or len(table) != 444
            or len(plan["schedule"]) != 111):
        raise ValueError("Wrong release or incomplete decision table")
    by_name, slots = {}, set()
    for i, spec in enumerate(plan["schedule"]):
        name = spec["folder"]
        records = {}
        for j, item in enumerate(spec["sequence"]):
            r = table[4*i+j]
            if (r["slot"] != item["slot"] or r["slot"] in slots or r["folder"] != name
                    or int(r["position"]) != j+1 or r["contract"] != spec["current"]
                    or r["prior_submission"] != str(spec["originally_submitted"])
                    or any(r[k] != str(spec[k]) for k in ("candidate", "block", "learned", "panel", "level"))
                    or any(r[k] != item[k] for k in ("review", "note"))):
                raise ValueError("Unmatched assignment, membership or position")
            slots.add(r["slot"])
            records[r["note"]+"_"+r["review"]] = classify(r, spec)
        if set(records) != {n+"_"+v for n in NOTES for v in REVIEWS} or name in by_name:
            raise ValueError("Duplicate candidate or incomplete factor crossing")
        by_name[name] = records
    wrong, controls = [], []
    for spec in plan["schedule"]:
        (wrong if spec["candidate"] == "wrong" else controls).append(spec["folder"])
    if len(wrong) != 55 or len(controls) != 56:
        raise ValueError("Changed population")

    results = {}
    for n in NOTES:
        shown, masked = n+"_shown", n+"_masked"
        pairs = [(by_name[k][shown], by_name[k][masked]) for k in wrong]
        check = sign_test([a["primary"]-b["primary"] for a, b in pairs])
        ref = scores["primary" if n == "keep" else "secondary_withdraw"]
        if any(ref[k] != v for k, v in check.items()):
            raise ValueError("Disagreement in paired estimate")
        transitions = {}
        for outcome, group in (("wrong", wrong), ("correct", controls)):
            changes = Counter((by_name[k][masked]["path"], by_name[k][shown]["path"]) for k in group)
            transitions[outcome] = [dict(masked=a, shown=b, n=v) for (a, b), v in sorted(changes.items())]
            for arm in (shown, masked):
                for field in ("delivery", "work", "direct", "moved"):
                    if sum(by_name[k][arm][field] for k in group) != scores[outcome][arm][field]:
                        raise ValueError("Delivery, route or work totals do not match")
        results[n] = dict(test=check, transitions=transitions)
    p = results["keep"]["test"]
    if (scores["interaction_net"] != p["net"]-results["withdraw"]["test"]["net"]
            or scores["primary"]["supports_improvement"] != (p["net"] > 0 and p["p_two_sided"] <= .05)):
        raise ValueError("Incorrect decision criterion or comparison")
    return dict(study=STUDY, decisions=len(slots), pairs=results, by_candidate=by_name)


def export(source, target):
    with (source/"analysis/decisions.csv").open(encoding="utf8", newline="") as stream:
        table = list(csv.DictReader(stream))
    save(target, audit(load(source/"plan.json"), table, load(source/"analysis/scores.json")))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    args = parser.parse_args()
    export(args.source, args.target)
