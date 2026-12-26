"""Reconstruct anonymous study margins from prior releases without model calls.

Counts for the private note identity check and price block summaries are
attested inputs. Public margins and all cross-interface matches are rechecked.
"""

import csv
import json
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path

from .evidence_units import DATA, LEVELS, require, verify

ROOT = Path(__file__).resolve().parents[1] / "benchmark-results"
COST = ROOT / "release-v2-commitment-cost-20261209"
COMPETE = ROOT / "release-v28-competing"
REPAIR = ROOT / "release-v40-symmetric-repair"
BOUND = ROOT / "release-v41-bound-release"
THIRD = ROOT / "release-v42-third-contract"
TOLERANCE = ROOT / "release-v43-nested-rollup"
PRICES = ROOT / "release-v44-priced-rollup"
STOPPED = ROOT / "release-v45-price-replication"
EXCHANGE = ROOT / "release-v46-history-exchange"


def read(path):
    return json.loads(path.read_bytes())


def rows(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def grouped(items, keys, field):
    result = defaultdict(dict)
    for item in items:
        key = tuple(item[k] for k in keys)
        require(item[field] not in result[key], "Duplicate action in a scene")
        result[key][item[field]] = item
    return result


def blocks(points):
    sums = Counter()
    for name, sign in points:
        sums[name] += sign
    v = list(sums.values())
    return dict(positive=sum(x > 0 for x in v), negative=sum(x < 0 for x in v), ties=v.count(0),
                omit=[sum(v) - max(v), sum(v) - min(v)], net=sum(v))


def describe(study, endpoint, evaluated, sources, points, first, second, *, count=1, score=None):
    signs = Counter(value for _, value in points)
    require(set(signs) <= set(LEVELS), "Out-of-range scene contrast")
    hist = [signs[d] for d in LEVELS]
    if score:
        require(first - second == score["net"], "Original net mismatch")
        expected = score.get("counts")
        if expected:
            require(hist == [expected[str(d)] for d in LEVELS], "Original scene count mismatch")
        else:
            require(hist[1:4] == [score[k] for k in ("negative", "zero", "positive")],
                    "Original direction mismatch")
    return dict(study=study, endpoint=endpoint, evaluated=evaluated, sources=sources,
                analysis="registered" if score else "descriptive", blocks=blocks(points),
                planned=len(points), opportunities=len(points) * count, first=first, second=second,
                delta_counts=hist, tail=str(Fraction(score["two_sided_p"])) if score else "")


def read_cost():
    result = read(COST / "result.json")
    paired = [r for r in rows(COST / "paired-outcomes.csv")
              if r["comparison"] == "workflow_minus_facts" and r["phase"] == "principal"]
    require(len(paired) * 2 == result["principal_tasks"] == 128, "Principal and conditional mixed")
    points = [(r["cohort"], int(r["early_paid_old_effect"])) for r in paired]
    margins = rows(DATA.parents[2] / "paper/author-data/reads.csv")
    counts = {r["condition"]: int(r["count"]) for r in margins if r["event"] == "pre_catalog_old_read"}
    return describe("read_cost", "pre_catalog_read", result["evaluation_tasks"], result["cohorts"],
                    points, counts["solidified"], counts["facts"])


def competing():
    data = rows(COMPETE / "analysis/decisions.csv")
    scenes = grouped(data, ("block", "target", "width"), "view")
    first = second = 0
    points = []
    for (block, _, _), arms in scenes.items():
        require(set(arms) == {"east", "west", "matched", "none", "both"}, "Bad competition arms")
        x, y = [arms[k]["product"] for k in ("east", "west")]
        own = int(x == "east") + int(y == "west")
        rival = int(x == "west") + int(y == "east")
        first += own
        second += rival
        points.append((block, own - rival))
    return describe("competing", "own_minus_rival", len(data), 16, points, first, second,
                    count=2, score=read(COMPETE / "analysis/scores.json")["registered"])


def schedule(root):
    plan = read(root / "plan.json")
    order = [dict(item, block=g["owner"]) for g in plan["schedule"] for item in g["sequence"]]
    lookup = {x["slot"]: x for x in order}
    require(len(order) == len(lookup), "Duplicate planned slot")
    return lookup


def history_recipes():
    require(read(BOUND / "plan.json")["history_source"] == REPAIR.name, "Unexpected histories")
    orders = {}
    for entry in schedule(BOUND).values():
        if entry["arm"] == "off":
            continue
        w = entry["writer"]
        order = entry["source_order"]
        require(orders.setdefault(w, order) == order, "Writer changed target")
    require(len(orders) == 8, "Expected two quartets")
    return orders


def cross_panel(root, orders):
    bound = root == BOUND
    key = "bound" if bound else "repair"
    data = rows(root / "analysis/decisions.csv")
    plan = schedule(root)
    require(set(plan) == {r["slot"] for r in data} and len(plan) == len(data), "Missing slot")
    observed = []
    for row in data:
        entry = plan[row["slot"]]
        require(all(str(entry[k]) == row[k] for k in ("arm", "width", "target")), "Plan mismatch")
        if entry["arm"] != "off":
            require(str(entry["writer"]) == row["writer"], "History mismatch")
        output = row["product" if bound else "submitted"]
        success = row["correct"] == "1" if bound else row["delivered"] == "True"
        require(success == (output == str(entry["target"])), "Product mismatches delivery")
        observed.append(dict(entry, output=output, success=success))
    scenes = grouped(observed, ("block", "target", "width"), "arm")
    paired = {}
    points = []
    first = second = off_wins = 0
    for (block, goal, width), arms in scenes.items():
        require(set(arms) == {"A", "B", "off", "matched"}, "Invalid arms")
        off = arms["off"]["success"]
        off_wins += off
        score = 0
        for name, shift in (("A", 1), ("B", 2)):
            item = arms[name]
            author = item["writer"]
            old = orders[author]
            require(old == goal ^ shift, "Stale workflow does not match source")
            hit = item["output"] == str(old)
            rival = item["output"] == str(3 ^ old)
            if not bound or off:
                first += hit
                second += rival
                score += int(hit) - int(rival)
            identity = author, goal, width
            require(identity not in paired, "Duplicate shared key")
            paired[identity] = (hit, item["success"], off)
        points.append((block, score))
    require(not bound or off_wins == len(points), "Cannot use unconditional bound product totals")
    focus = describe(key, "own_minus_rival_given_off" if bound else "own_minus_rival", len(data),
                     len(orders), points, first, second, count=2,
                     score=read(root / "analysis/scores.json")["registered"])
    deliveries = dict(unique_off=len(points), unique_off_success=off_wins,
                      both=sum(ok and off for _, ok, off in paired.values()),
                      losses=sum(off and not ok for _, ok, off in paired.values()),
                      rescues=sum(ok and not off for _, ok, off in paired.values()),
                      neither=sum(not ok and not off for _, ok, off in paired.values()),
                      old_losses=sum(hit and off for hit, _, off in paired.values()),
                      old_when_off_failed=sum(hit and not off for hit, _, off in paired.values()))
    return focus, paired, deliveries


def match(left, right):
    require(left.keys() == right.keys() and len(left) == 64, "Mismatched history/target/width")
    cells = {(True, True): "both", (True, False): "left_only",
             (False, True): "right_only", (False, False): "neither"}
    def overlaps(keys):
        counts = Counter(cells[left[k][0], right[k][0]] for k in keys)
        return {item: counts[item] for item in cells.values()}

    margins = {}
    for title, depth in (("unrestricted", 0), ("history", 1), ("history_target", 2)):
        groups = defaultdict(list)
        for k in left:
            groups[k[:depth]].append(k)
        groups_by_size = Counter(
            (len(keys), sum(left[k][0] for k in keys), sum(right[k][0] for k in keys))
            for keys in groups.values()
        )
        margins[title] = [[*sizes, freq] for sizes, freq in sorted(groups_by_size.items())]
    require(all({k[2] for k in keys} == {1, 2, 3, 4} for keys in groups.values()), "Width mismatch")
    a = {k[0] for k in left if left[k][0]}
    b = {k[0] for k in right if right[k][0]}
    return dict(overlap=overlaps(left), off_success_in_both=overlaps(
        k for k in left if left[k][2] and right[k][2]),
        histories_with_hit=dict(repair=len(a), bound=len(b), shared=len(a & b)), margins=margins)


def third():
    data = rows(THIRD / "analysis/decisions.csv")
    scenes = grouped(data, ("group", "scene"), "arm")
    points = []
    first = second = 0
    for (group, _), arms in scenes.items():
        if set(arms) == {"off", "matched"}:
            continue
        require(set(arms) == {"off", "mixed", "uniform"}, "Unexpected comparison")
        blank, mixed, uniform = (arms[k]["label"] == "correct" for k in ("off", "mixed", "uniform"))
        first += blank and not uniform
        second += blank and not mixed
        points.append((group, int(blank) * (int(mixed) - int(uniform))))
    used = len({r["writer"] for r in data if r["writer"]})
    return describe("third", "off_loss_uniform_minus_mixed", len(data), used, points, first, second,
                    score=read(THIRD / "analysis/scores.json")["registered"])


def tolerance():
    pairs = rows(TOLERANCE / "analysis/pairs.csv")
    changed = [x for x in pairs if x["changed"] == "True"]
    points = [(x["owner"], int(x["primary"])) for x in changed]
    a, b = (sum(x[arm + "_label"] == "obsolete" for x in changed) for arm in ("note", "off"))
    require(all(int(x["primary"]) == int(x["note_label"] == "obsolete") - int(x["off_label"] == "obsolete")
                for x in changed), "Check obsolete products")
    return describe("tolerance", "invalid_old_note_minus_off", 2 * len(pairs), 6, points, a, b,
                    score=read(TOLERANCE / "analysis/summary.json")["registered"])


def price_rows(groups):
    price = rows(PRICES / "outcomes.csv")
    changed = next(x for x in price if x["schedule"] == "reversed" and x["options"] == "multiple")
    require(int(changed["both_old"]) == 0, "Handle ties separately")
    n = int(changed["pairs"])
    x, y = int(changed["note_only_old"]), int(changed["off_only_old"])
    published = rows(DATA.parents[2] / "paper/author-data/effects.csv")
    tail = next(r["exact_two_sided"] for r in published if r["study"] == "prices")
    yield dict(study="prices", endpoint="costly_old_note_minus_off", analysis="registered",
               sources=6, evaluated=2 * sum(int(r["pairs"]) for r in price), blocks=groups["44"],
               first=x, second=y, planned=n, opportunities=n, delta_counts=[0, y, n-x-y, x, 0], tail=tail)

    stop = read(STOPPED / "stopped-groups.json")
    cells = [r for r in stop["profile"]
             if r["ledger"] == "growing" and r["schedule"] == "reversed" and r["width"] > 1]
    n = sum(r["complete"] for r in cells)
    x = sum(r["note_old"] for r in cells)
    m = sum(r["planned"] for r in cells)
    require(sum(r["off_old"] + r["note_alone"] + r["off_alone"] for r in cells) == 0, "Incomplete margins")
    require(m == 18 and n == 16 and stop["joint_choices"]["unobserved"]["unobserved"] == m - n,
            "Wrong stopped count")
    yield dict(study="interrupted", endpoint="costly_old_note_minus_off", analysis="stopped",
               sources=stop["authors"], evaluated=sum(int(r["n"]) for r in rows(STOPPED / "execution-counts.csv")),
               blocks=groups["45"], first=x, second=0, planned=m, opportunities=n,
               delta_counts=[0, 0, n-x, x, 0], tail="")

    primary = read(EXCHANGE / "contrast.json")
    counts = read(EXCHANGE / "counts.json")
    cells = [c for c in counts["cells"] if c["width"] > 1]
    n = sum(c["count"] for c in cells)
    x, y, z = (sum(c["sign_counts"][i] for c in cells) for i in range(3))
    require(x + y + z == n and n == primary["primary"]["scenes"], "Bad exchange counts")
    for c in cells:
        require(c["arms"]["cheap_history"]["target"] == c["arms"]["off"]["target"] == 0,
                "Account for joint old choices in exchange")
    require(x-y == primary["primary"]["net"] and groups["46"]["omit"] == counts["block_summary"]["omit_one_range"],
            "Block summary mismatch")
    yield dict(study="exchange", endpoint="costly_old_high_minus_low", analysis="registered",
               sources=2 * primary["paired_writers"], evaluated=sum(c["count"] for c in counts["cells"]) * 3,
               blocks=groups["46"], first=x, second=y, planned=n, opportunities=n,
               delta_counts=[0, y, z, x, 0], tail=primary["test"]["two_sided"])


def rebuild(provenance, price_blocks):
    orders = history_recipes()
    left, a, repair = cross_panel(REPAIR, orders)
    right, b, bound = cross_panel(BOUND, orders)
    paired = match(a, b)
    paired["delivery"] = {"repair": repair, "bound": bound}
    masked = read(ROOT / "identification-controls/order-fields/evidence.json")["studies"]
    require(masked["28"]["study"] == COMPETE.name, "Wrong shared study")
    field = dict(records=sum(v["decisions"] for v in masked.values()),
                 from_competing=masked["28"]["decisions"])
    return dict(provenance=provenance, paired=paired, field_control=field,
                studies=[read_cost(), competing(), left, right, third(), tolerance(), *price_rows(price_blocks)])


def check_public_release():
    frozen = read(DATA / "block-counts.json")
    positions = {"prices": "44", "interrupted": "45", "exchange": "46"}
    blocks_in = {positions[r["study"]]: r["blocks"] for r in frozen["studies"] if r["study"] in positions}
    actual = rebuild(frozen["provenance"], blocks_in)
    require(actual == frozen, "Previous releases disagree with evidence units")
    verify(DATA)


if __name__ == "__main__":
    check_public_release()
    print("Public evidence margins, paired decisions and overlap verified.")
