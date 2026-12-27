"""Cross-width carryover of costly old solutions, using v48 public totals only.

The counterfactual tables have no history identifiers or exposure order. A cell
is (A job 0, A job 1, B job 0, B job 1), with two exposures at each position.
"""
from collections import Counter
from functools import lru_cache
from hashlib import sha256
from itertools import product
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[1] / "release-v48-crossed-notes"
EMPTY = (0, 0, 0, 0)
POSSIBLE = tuple(product(range(3), repeat=4))


def sign(x):
    return (x > 0) - (x < 0)


def jobs(cell):
    a, b, c, d = cell
    return a - c, b - d


def within(cell):
    x, y = jobs(cell)
    return x * y


def contrast(source, target, *, rotate=False):
    """One block. Ties at the source contribute zero. Keep both job rotations."""
    x, y = jobs(source)
    u, v = jobs(target)
    if rotate:
        return sign(x) * v + sign(y) * u
    return sign(x + y) * (u + v)


def signed_summary(values):
    n = len(values)
    if not n:
        raise ValueError("No blocks")
    total = sum(values)
    return {
        "blocks": n, "denominator": 4 * n, "numerator": total,
        "positive": sum(x > 0 for x in values), "negative": sum(x < 0 for x in values),
        "zero": values.count(0), "largest_absolute": max(map(abs, values)),
        "omit_one_numerator": [total - max(values), total - min(values)] if n > 1 else None,
        "omit_one_denominator": 4 * (n - 1) if n > 1 else None,
    }


def _valid(cell):
    return len(cell) == 4 and all(type(x) is int and 0 <= x <= 2 for x in cell)


def compare(pairs):
    """The reverse and crossed-job checks all use the very same histories."""
    pairs = list(pairs)
    if any(len(pair) != 2 or not all(map(_valid, pair)) for pair in pairs):
        raise ValueError("Expected counts of 0 to 2 for each note and job at each width")
    direction = [(sign(sum(jobs(a))), sign(sum(jobs(b)))) for a, b in pairs]
    return {
        "source_ranked": sum(x != 0 for x, _ in direction),
        "target_ranked": sum(y != 0 for _, y in direction),
        "both_ranked": sum(x * y != 0 for x, y in direction),
        "forward": signed_summary([contrast(a, b) for a, b in pairs]),
        "reverse": signed_summary([contrast(b, a) for a, b in pairs]),
        "rotated": signed_summary([contrast(a, b, rotate=True) for a, b in pairs]),
    }


def _signs(values):
    return dict(positive=sum(v > 0 for v in values), negative=sum(v < 0 for v in values),
                tied=values.count(0))


def _omissions(values):
    total = sum(values)
    return [total - max(values), total - min(values)]


def _matches_change(values, released):
    return (len(values) == released["blocks"] and sum(values) == released["numerator"]
            and _omissions(values) == released["omit_one_sum_range"]
            and all(released[k] == v for k, v in _signs(values).items()))


def _multisets(n, ones, twos):
    """Ignore history order within one width. A discordant duplicate cell has count 1."""
    if not (0 <= ones and 0 <= twos and ones + twos <= 4 * n):
        raise ValueError("Inconsistent duplicate margins")
    choices = [(c, c.count(1), c.count(2)) for c in POSSIBLE
               if c != EMPTY and c.count(1) <= ones and c.count(2) <= twos]

    def walk(start, left, single, double):
        if not single and not double:
            yield (EMPTY,) * left
            return
        if single + double > 4 * left:
            return
        for pos in range(start, len(choices)):
            cell, u, v = choices[pos]
            if u <= single and v <= double:
                for rest in walk(pos, left - 1, single - u, double - v):
                    yield (cell,) + rest

    yield from walk(0, n, ones, twos)


def _panels(row):
    n = row["blocks"]
    single = row["discordant_cells"]
    twice = row["workflow"]["old"] - single
    if twice % 2:
        raise ValueError("Impossible old-choice marginal")
    for panel in _multisets(n, single, twice // 2):
        products = [within(c) for c in panel]
        signs = _signs(products)
        signs["zero"] = signs.pop("tied")
        if sum(products) != row["sum_product"] or signs != row["signs"]:
            continue
        note = sum(sum(jobs(c)) ** 2 for c in panel)
        task = sum((a + c - b - d) ** 2 for a, b, c, d in panel)
        if ((note - single) / (16 * n) == row["note_squared_mean"]
                and (task - single) / (16 * n) == row["task_squared_mean"]):
            yield panel


def _alignments(panel):
    """Place the second width against a fixed first width without duplicate permutations."""
    left = Counter(panel)

    def walk(n):
        if not n:
            yield ()
            return
        for cell in left:
            if left[cell]:
                left[cell] -= 1
                for rest in walk(n - 1):
                    yield (cell,) + rest
                left[cell] += 1

    yield from walk(len(panel))


def _check_cost_support(counts):
    """The sparse calculation below applies to these specific released margins."""
    if counts["study"] != "release-v48-crossed-notes" or counts["enrollment"]["distinct"] != 10:
        raise ValueError("Expected the distinct v48 panel")
    for width, delivered, best, work, complete in ((8, 80, 74, 72, 20), (16, 79, 72, 76, 19)):
        row = counts["distinct"][f"repriced_{width}"]
        f, w = row["facts"], row["workflow"]
        if (row["blocks"] != 10 or f["decisions"] != 20 or f["delivered"] != 20
                or f["optimal"] != 20 or f["old"] or f["delivered_work"] != 20 * 22
                or w["decisions"] != 80 or w["old"] != 6 or w["optimal"] != best
                or w["delivered"] != delivered or w["delivered_regret"] != work
                or row["jointly_delivered_comparisons"] != delivered
                or row["joint_work_difference_sum"] != work
                or row["complete_work_difference_sum"] != work
                or row["complete_jobs"] != complete):
            raise ValueError("Cannot equate old deliveries with paired losses on this panel")


@lru_cache(maxsize=256)
def _complete_support(totals, work_signature):
    """Place one missing delivery and one other +4 cost, never price an undelivered job.

    The 19 complete jobs carry all +76 excess. The dropped job thus has no
    costly old choices. The other job in its block can still contribute.
    """
    work = json.loads(work_signature)
    result = []
    for dropped, (_, _, u, v) in enumerate(totals):
        if u and v:
            continue
        for other, (_, _, i, j) in enumerate(totals):
            space = 4 if other == dropped else 8
            if i + j >= space:
                continue
            complete = [12 * (a + b - c - d) + 4 * (k == other)
                        for k, (c, d, a, b) in enumerate(totals) if k != dropped]
            if _matches_change(complete, work):
                result.append(dropped)
                break
    return tuple(result)


def compatible(counts, diagnostic):
    """Possible tables given the specified published margins. No probability weights."""
    _check_cost_support(counts)
    changes = diagnostic["distinct_width_contrasts"]["repriced"]
    sensitivity = counts["sensitivity"]
    work = json.dumps(changes["complete_block_work"], sort_keys=True)
    hi = list(_panels(counts["distinct"]["repriced_16"]))
    for low in _panels(counts["distinct"]["repriced_8"]):
        for upper in hi:
            for high in _alignments(upper):
                pairs = tuple(zip(low, high, strict=True))
                if not _matches_change([sum(b) - sum(a) for a, b in pairs], changes["old"]):
                    continue
                sums = [within(a) + within(b) for a, b in pairs]
                if (dict(**_signs(sums), leave_one_out_range=_omissions(sums)) != sensitivity
                        or sum(sums) != counts["primary"]["statistic"]):
                    continue
                totals = tuple((a + c, b + d, e + g, f + h)
                               for (a, b, c, d), (e, f, g, h) in pairs)
                omitted = _complete_support(totals, work)
                if omitted:
                    yield pairs, omitted


def projections(pairs, omitted):
    report = compare(pairs)
    parts = [contrast(a, b) for a, b in pairs]
    peak = max(map(abs, parts))
    yield "ranked_at_8", report["source_ranked"]
    yield "ranked_at_16", report["target_ranked"]
    yield "ranked_at_both", report["both_ranked"]
    yield "maximum_absolute_block", peak
    for key in ("forward", "reverse", "rotated"):
        yield key, report[key]["numerator"]
    for i, v in enumerate(parts):
        base = sum(parts) - v
        yield "omit_one", base
        if abs(v) == peak:
            yield "omit_largest", base
        if i in omitted:
            yield "complete_only", base


def derive(counts, diagnostic):
    possible = {}
    for pairs, omitted in compatible(counts, diagnostic):
        for key, value in projections(pairs, omitted):
            possible.setdefault(key, set()).add(value)
    if not possible:
        raise ValueError("No tables satisfy the reported summaries")
    return {k: sorted(v) for k, v in possible.items()}


def release():
    sources = {name: (SOURCE / name).read_bytes() for name in ("counts.json", "diagnostic.json")}
    return {
        "study": "release-v48-crossed-notes",
        "type": "post_hoc_projection_from_public_margins",
        "inputs_sha256": {name: sha256(raw).hexdigest() for name, raw in sources.items()},
        "denominators": {"forward": 40, "reverse": 40, "rotated": 40, "complete_only": 36,
                         "omit_one": 36, "omit_largest": 36},
        "possible_values": derive(json.loads(sources["counts.json"]), json.loads(sources["diagnostic.json"])),
    }


if __name__ == "__main__":
    if release() != json.loads((HERE / "grouped.json").read_bytes()):
        raise SystemExit("Public projection mismatch")
    print("v48 public projections verified")
