"""Where can one and the same note both help and hurt? Descriptive paired analysis."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path

from .common34_design import VIEWS
from .common34_layers import paired_authors, signature, table
from .common34_public import details, restore
from .runner import load, save


def mirror(pair, rows, facts, paths):
    """Two targets, one changed side, identical underlying files, writer and method menu."""
    stable, changed = rows[pair["stable"]], rows[pair["changed"]]
    base = facts[stable["scene"]]
    ref = facts[changed["scene"]]
    if (any(stable[k] != changed[k] for k in ("block", "width", "rotation", "source", "source_order"))
            or base["target"] != stable["target"] or ref["target"] != changed["target"]
            or stable["source_order"] != stable["target"] or stable["target"] ^ changed["target"] not in (1, 2)):
        raise ValueError("Unmatched author or file pair")
    a, b = signature(paths[ref["slot"]]), signature(paths[changed["slot"]])
    gain = not base["delivered"] and stable["delivered"]
    lost = ref["delivered"] and not changed["delivered"]
    matched = lost and changed["follows"]
    return dict(writer=stable["source"], width=stable["width"], stable_F=base["slot"], stable_M=stable["slot"],
                changed_F=ref["slot"], changed_stale=changed["slot"], block=stable["block"],
                slot_gap=changed["position"]-stable["position"], crosses=not base["delivered"] and ref["delivered"],
                stable_gain=gain, stable_loss=base["delivered"] and not stable["delivered"],
                changed_gain=not ref["delivered"] and changed["delivered"], changed_loss=lost,
                stale_product_loss=matched, stale_product_same_route=matched and a is not None and a == b,
                joint=gain and lost, joint_stale_product=gain and matched)


def summary(pairs):
    keys = ("crosses", "stable_gain", "stable_loss", "changed_gain", "changed_loss", "stale_product_loss",
            "stale_product_same_route", "joint", "joint_stale_product")
    count = dict(pairs=len(pairs), writers=len({p["writer"] for p in pairs}))
    for key in keys:
        count[key] = sum(p[key] for p in pairs)
    if not count["joint_stale_product"] <= count["joint"] <= count["crosses"]:
        raise ValueError("Overcounted shared reference")
    return count


def diagnose(source):
    pl, acts, ledger = (load(source/(name+".json")) for name in ("plan", "actions", "model-decisions"))
    rows, stats, _ = restore(pl, acts, ledger)
    items = list(details(pl, rows, ledger, acts["pipe_required"]))
    paths = {r["slot"]: r for r in rows}
    index = {r["slot"]: r for r in items}
    f, _, e, w = VIEWS
    facts = {x["scene"]: x for x in items if x["view"] == f}
    records = [mirror(p, index, facts, paths) for p in paired_authors(items)]
    if len(records) != len(facts) or any(r["slot_gap"] == 0 for r in records):
        raise ValueError("Missing or overlapping mirrors")
    lags = defaultdict(list)
    for scene in stats["scenes"]:
        gap = abs(scene["order"].index(e)-scene["order"].index(w))
        lags[str(gap)].append(scene)
    by_gap = {k: table(v, paths) for k, v in lags.items()}
    if sum(s["numerator"] for s in by_gap.values()) != stats["registered"]["net"]:
        raise ValueError("Lag totals disagree")
    return dict(all_pairs=summary(records), paired_rows=records, by_EW_slot_distance=by_gap,
                by_sequence={k: summary([r for r in records if (r["slot_gap"] > 0) == v])
                             for k, v in (("matched_first", True), ("stale_first", False))},
                writer_pair_counts=dict(Counter(str(r["writer"]) for r in records)))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, diagnose(args.source))
