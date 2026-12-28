"""Secondary descriptive check of price-sensitive choices, with no access to private text."""

from collections import Counter

from . import openness47_design as h
from .awm64_design import ARMS
from .awm64_score import indexed
from .openness47_score import verify
from .schedule_offers import require


def category(group, width, changed, row):
    require(width in h.WIDTHS[1:])
    result = verify(row, h.task(group, item=dict(width=width, changed=changed)))
    if not result["delivered"]:
        return "miss"
    if row["plan"] == h.display(h.A, group["names"]):
        require(result["regret"] == (12 if changed else 0))
        return "old"
    if row["plan"] == h.display(h.B, group["names"]):
        require(result["regret"] == (0 if changed else 12))
        return "alternative"
    require(not result["optimal"])
    return "other"


def signature(stable, changed):
    """Classify four independent choices on a single sheet. No temporal order assumed."""
    if stable != ("old", "old"):
        return "outside"
    if "miss" in changed:
        return "miss"
    return {("alternative", "old"): "harm", ("old", "alternative"): "benefit",
            ("alternative", "alternative"): "both_adjust", ("old", "old"): "both_repeat"}.get(
                changed, "other")


def distribution(values):
    counts = Counter(values)
    keys = ("outside", "miss", "harm", "benefit", "both_adjust", "both_repeat", "other")
    require(set(counts) <= set(keys))
    return dict(total=len(values), common_stable=len(values) - counts["outside"],
                **{k: counts[k] for k in keys})


def summarize(rows):
    methods = {}
    for arm in ARMS[1:]:
        categories = [signature((s["facts"], s[arm]), (c["facts"], c[arm])) for s, c in rows]
        methods[arm] = distribution(categories)
    # Common denominator across methods. Study both agreement and discordance.
    common = [c for s, c in rows if set(s.values()) == {"old"} and c["facts"] == "alternative"]
    patterns = Counter()
    for choice in common:
        if "miss" in choice.values():
            patterns["miss"] += 1
        elif "other" in choice.values():
            patterns["other"] += 1
        else:
            pattern = "".join("1" if choice[a] == "old" else "0" for a in ARMS[1:])
            patterns[pattern] += 1
    return dict(compared=methods, shared_stable_facts_adjusted=len(common),
                pattern_order=list(ARMS[1:]), patterns=dict(sorted(patterns.items())))


def price_response(groups, report):
    """Derive anonymous counts after full native replay. Training qualifications precede tests."""
    buffers = {scope: {w: [] for w in h.WIDTHS[1:]}
               for scope in ("assigned", "both_practices_and_all_memories")}
    for group, hist, cells in indexed(groups, report):
        require(len(hist["old"]) == 2)
        same_history = (all(verify(x, h.task(group, old=i))["delivered"]
                            for i, x in enumerate(hist["old"]))
                        and all(hist["notes"][a] is not None for a in ARMS[1:]))
        for w in h.WIDTHS[1:]:
            pair = [{a: category(group, w, flag, cells[w, flag][a]) for a in ARMS}
                    for flag in (False, True)]
            buffers["assigned"][w].append(pair)
            if same_history:
                buffers["both_practices_and_all_memories"][w].append(pair)
    require(all(len(records) == 32 for records in buffers["assigned"].values()))
    return {scope: {str(w): summarize(records) for w, records in widths.items()}
            for scope, widths in buffers.items()}
