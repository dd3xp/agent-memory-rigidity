"""Does the same saved history appear in both types of delivery contrast?"""

from collections import Counter, defaultdict
from dataclasses import dataclass

from .evidence_units import DATA, as_csv, require
from .unit_sources import BOUND, REPAIR, grouped, history_recipes, rows, schedule

OUTPUT = DATA.parent / "validity-roles" / "support.csv"


@dataclass(frozen=True)
class Exposure:
    history: int
    width: int
    applicable: bool
    baseline: bool
    delivered: bool
    old_product: bool

    def __post_init__(self):
        if self.applicable:
            require(self.delivered == self.old_product, "Matching recipe must produce the goal")
        else:
            require(not (self.delivered and self.old_product), "Expired product delivered")


def exposures(root, sources):
    """Pair before grouping. Use the off decision from the same scene only."""
    require(root in (REPAIR, BOUND), "Unsupported release")
    plan = schedule(root)
    data = rows(root / "analysis/decisions.csv")
    require(len(data) == len(plan) == 128 and {x["slot"] for x in data} == set(plan), "Missing data")
    records = []
    for row in data:
        x = plan[row["slot"]]
        require(all(row[k] == str(x[k]) for k in ("arm", "target", "width")), "Wrong role")
        if x["arm"] != "off":
            require(str(x["writer"]) == row["writer"], "Wrong source")
        product = row["submitted"] if root == REPAIR else row["product"]
        delivered = row["delivered"] == "True" if root == REPAIR else row["correct"] == "1"
        require(delivered == (str(x["target"]) == product), "Inconsistent observed product")
        records.append(dict(x, delivered=delivered, result=product))
    scenes = grouped(records, ("block", "target", "width"), "arm")
    roles = {"matched": 0, "A": 1, "B": 2}
    require(len(scenes) == 32, "Unexpected panel")
    assigned = set()
    result = []
    for (_, target, width), arms in scenes.items():
        require(set(arms) == set(roles) | {"off"}, "Missing comparison")
        baseline = arms["off"]["delivered"]
        for name, bit in roles.items():
            item = arms[name]
            history = item["writer"]
            require(sources[history] ^ target == bit, "Unexpected applicability")
            key = (history, width, bit)
            require(key not in assigned, "Repeated role within a width")
            assigned.add(key)
            result.append(Exposure(history, width, bit == 0, baseline, item["delivered"],
                                   item["result"] == str(sources[history])))
    require(assigned == {(h, w, b) for h in sources for w in range(1, 5) for b in range(3)},
            "Incomplete role rotation")
    return result


def profile(events):
    applicable = [e for e in events if e.applicable]
    stale = [e for e in events if not e.applicable]
    require(applicable and len(stale) == 2 * len(applicable), "Unbalanced role rotation")
    can_help = any(not e.baseline for e in applicable)
    can_hurt = any(e.baseline for e in stale)
    help_observed = any(not e.baseline and e.delivered for e in applicable)
    old_loss = any(e.baseline and e.old_product for e in stale)
    gain = sum(int(e.delivered) - int(e.baseline) for e in applicable)
    stale_gain = sum(int(e.delivered) - int(e.baseline) for e in stale)
    return dict(eligible=can_help and can_hurt, can_help=can_help, can_hurt=can_hurt,
                rescue=help_observed, old_loss=old_loss, sign_flip=gain > 0 and stale_gain < 0,
                strict=gain > 0 and stale_gain < 0 and old_loss)


def summarize(events, width):
    by_key = defaultdict(list)
    for e in events:
        by_key[e.history, e.width if width else None].append(e)
    counts = Counter()
    for group in by_key.values():
        r = profile(group)
        counts.update(r)
        counts["both"] += r["rescue"] and r["old_loss"]
        counts["rescue_in_eligible"] += r["eligible"] and r["rescue"]
        counts["loss_in_eligible"] += r["eligible"] and r["old_loss"]
    require(bool(by_key), "Empty panel")
    n = counts["eligible"]
    x, y = counts["rescue_in_eligible"], counts["loss_in_eligible"]
    lower, upper = max(0, x + y - n), min(x, y)
    require(lower <= counts["both"] <= upper and counts["strict"] <= counts["both"], "Bad overlap")
    return dict(unit="history_width" if width else "history", units=len(by_key), **counts,
                min_both=lower if n else "", max_both=upper if n else "")


def table():
    sources = history_recipes()
    results = []
    for root, title in ((REPAIR, "repair"), (BOUND, "bound")):
        events = exposures(root, sources)
        whole, fixed = [summarize(events, w) for w in (False, True)]
        # One author can contribute several widths but is counted once at history level.
        require(fixed["units"] == 4 * whole["units"] == 32, "Width mismatch")
        outcomes = {
            key: sum(not e.baseline and e.delivered for e in events if e.applicable == applicable)
            for key, applicable in (("matched_rescues", True), ("stale_rescues", False))
        }
        for label, applicable in (("matched_losses", True), ("stale_losses", False)):
            outcomes[label] = sum(e.baseline and not e.delivered for e in events if e.applicable == applicable)
        outcomes["directional_losses"] = sum(
            not e.applicable and e.baseline and e.old_product for e in events)
        check = next(row for row in rows(DATA / "delivery.csv") if row["study"] == title)
        for source, target in (("stale_rescues", "rescues"), ("stale_losses", "losses"),
                               ("directional_losses", "old_losses")):
            require(outcomes[source] == int(check[target]), "Prior margin mismatch")
        results.extend(dict(study=title, **summary, **outcomes) for summary in (whole, fixed))
    return as_csv(results)


if __name__ == "__main__":
    require(OUTPUT.read_text(encoding="utf-8") == table(), "Stale role audit")
    print("Verified role rotation, eligible units and two-direction contrasts.")
