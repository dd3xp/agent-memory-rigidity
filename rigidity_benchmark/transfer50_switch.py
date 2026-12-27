"""Secondary accounting for a complete, independently verified transfer panel."""

from .distant49_design import WIDTHS, allowed_slots, job
from .distant49_score import anchor, verify
from .transfer50_design import ADMITTED, CAP, STUDY


def part():
    return dict(n=0, excess=0, alternative_optimal=0)


def breakdown(quartets):
    """Input prices, stable then changed, facts before procedure. None means no delivery."""
    if not quartets:
        raise ValueError("Missing comparison")
    groups = {key: dict(procedure_only=part(), facts_only=part())
              for key in ("common_origin", "other_joint", "alternative_failed")}
    start = joint = stable_delta = changed_delta = difference = matched = remaining = 0
    for fa, pa, fb, pb in quartets:
        if any(x is not None and (type(x) is not int or x not in range(62, 75, 2))
               for x in (fa, pa, fb, pb)):
            raise ValueError("Unexpected delivered price")
        # The old plan is the unique minimum at stable prices and unique maximum after reversal.
        shared = fa == pa == 62
        offered = fb is not None and pb is not None
        start += shared
        joint += offered
        matched += shared and offered
        stable_delta += (pa == 62) - (fa == 62)
        delta = (pb == 74) - (fb == 74)
        changed_delta += delta
        if offered:
            difference += pb-fb
            if not delta:
                remaining += pb-fb
        if delta:
            group = "common_origin" if shared else "other_joint"
            key = "procedure_only" if delta > 0 else "facts_only"
            out = groups[group if offered else "alternative_failed"][key]
            out["n"] += 1
            if offered:
                out["excess"] += abs(pb-fb)
                out["alternative_optimal"] += min(pb, fb) == 62
    signed = sum(v["procedure_only"]["excess"]-v["facts_only"]["excess"] for v in groups.values())
    count = sum(v["procedure_only"]["n"]-v["facts_only"]["n"] for v in groups.values())
    if signed + remaining != difference or count != changed_delta:
        raise ValueError("Cost or count mismatch")
    for values in groups["alternative_failed"].values():
        values.update(excess=None, alternative_optimal=None)
    return dict(histories=len(quartets), both_old_stable=start, both_delivered_changed=joint,
                both_old_stable_and_both_delivered_changed=matched,
                old_gap_stable=stable_delta, old_gap_changed=changed_delta,
                changed_price_gap_joint=difference, gap_without_old_disagreement=remaining,
                changed_old_disagreements=groups)


def checked_panel(plan, rows, scores):
    """Run only after the allocation, calls and complete report have passed offline replay."""
    if (scores["study"] != STUDY or scores["complete"] is not True or len(rows) != CAP
            or scores["pairs"] != CAP//2 or scores["unmatched"] or len(scores["cells"]) != 8):
        raise ValueError("Only a complete panel may be described")
    slots = allowed_slots(plan)
    owners = {g["owner"]: g for g in plan["schedule"]}
    seen, cells = set(), {}
    for row in rows:
        s, who, w, fee, arm = (row[k] for k in ("slot", "owner", "width", "changed", "arm"))
        meta = slots[s]
        if (s in seen or meta["phase"] != "evaluation" or arm not in ("procedure", "facts")
                or meta["block"] != who or meta["width"] != w or meta["changed"] is not fee
                or meta["scene"] != row["scene"] or meta["position"] != row["position"]):
            raise ValueError("Unexpected or repeated setting")
        seen.add(s)
        table = cells.setdefault(who, {})
        key = w, fee, arm
        if key in table:
            raise ValueError("Repeated arm")
        g = owners[who]
        record = verify(row["outcome"], job(g, row), anchor(g))
        price = record["price"] if record["delivered"] else None
        if (price == (74 if fee else 62)) != record["old"]:
            raise ValueError("Anchor identity is ambiguous")
        table[key] = price
    if len(cells) != ADMITTED or any(len(table) != 16 for table in cells.values()):
        raise ValueError("Incomplete quartets")
    full = {(r["width"], r["changed"]): r for r in scores["cells"]}
    results = []
    for w in WIDTHS:
        quartets = [tuple(table[w, flag, arm] for flag in (False, True) for arm in ("facts", "procedure"))
                    for table in cells.values()]
        summary = breakdown(quartets)
        stable, changed = full[w, False], full[w, True]
        if (summary["old_gap_stable"] != stable["old_gap"]["total"]
                or summary["old_gap_changed"] != changed["old_gap"]["total"]
                or summary["both_delivered_changed"] != changed["paired"]["n"]
                or summary["changed_price_gap_joint"] != changed["paired"]["total"]):
            raise ValueError("Inconsistent with original paired results")
        results.append(dict(width=w, **summary))
    return dict(secondary=True, causal=False, exposure_count=CAP, by_width=results)
