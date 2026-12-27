"""Independent count and width checks on complete verified crossed-note reports.

Inputs stay private. No model interface, submission parser, scorer or live reader.
"""
from collections import Counter, defaultdict
from itertools import permutations

from .crossed48_support import independent_check


LABELS = tuple(sorted(set(permutations(("left", "right", "facts", "right", "left")))))
WIDTHS = (8, 16)


def _place(plan, report):
    """Read old actions directly from successful acquisition and recreate assignments."""
    placement = report["allocation"]
    if (len(placement) != 80 or any(type(x) is not int or not 0 <= x < 30 for x in placement)
            or len(plan["schedule"]) != 10 or len(report["histories"]) != 20):
        raise ValueError("Invalid experimental dimensions")
    rows = {r["slot"]: r for r in report["rows"]}
    if len(rows) != len(report["rows"]):
        raise ValueError("Duplicate exposure")
    groups = {}
    for block, enrolled in zip(plan["schedule"], report["enrollment"], strict=True):
        b = block["owner"]
        if b != enrolled["owner"] or b in groups:
            raise ValueError("Inconsistent block")
        if not enrolled["admitted"]:
            continue
        histories = report["histories"][2*b-2:2*b]
        archived = [a for h in histories for a in h["old"]]
        old = archived[0]["plan"]
        if (len(archived) != 4 or old is None or
                any(not a["delivered"] or a["plan"] != old for a in archived)):
            raise ValueError("Missing shared old plan")
        if (histories[0]["note"] == histories[1]["note"]) != enrolled["sham"]:
            raise ValueError("Wrong panel")
        tasks = defaultdict(lambda: defaultdict(list))
        for x in block["sequence"]:
            if x["slot"] not in rows:
                raise ValueError("Incomplete placement")
            row = rows.pop(x["slot"])
            arm = LABELS[placement[x["scene"]-1]][x["position"]]
            if (row["owner"] != b or row["arm"] != arm
                    or any(row[key] != value for key, value in x.items())):
                raise ValueError("Unexpected placement")
            out = row["outcome"]
            hit = out["plan"] == old
            if hit and (not out["delivered"] or out["cost"] != (34 if x["changed"] else 22)):
                raise ValueError("Incompatible anchor")
            tasks[x["changed"], x["width"], x["twin"]][arm].append(
                (int(hit), int(out["delivered"]), out["cost"]))
        if len(tasks) != 8 or any({k: len(v) for k, v in task.items()} !=
                                  dict(left=2, right=2, facts=1) for task in tasks.values()):
            raise ValueError("Incomplete pair")
        groups[b] = enrolled["sham"], dict(tasks)
    if rows:
        raise ValueError("Unassigned decisions")
    return groups


def _cell(tasks, changed, width):
    jobs = [tasks[changed, width, t] for t in (0, 1)]
    counts = [sum(y[0] for y in job[arm]) for arm in ("left", "right") for job in jobs]
    old, delivery, work = 0, 0, 0
    complete = True
    for job in jobs:
        baseline, = job["facts"]
        for decision in job["left"] + job["right"]:
            old += decision[0] - baseline[0]
            delivery += decision[1] - baseline[1]
            complete &= bool(decision[1] and baseline[1])
            work += decision[2] - baseline[2]
    return counts, (old, delivery, work if complete else None)


def signed(values):
    total = sum(values)
    loo = [total-v for v in values] if len(values) > 1 else []
    return dict(blocks=len(values), positive=sum(x > 0 for x in values),
                negative=sum(x < 0 for x in values), tied=values.count(0), numerator=total,
                denominator=8*len(values), omit_one_sum_range=[min(loo), max(loo)] if loo else None)


def summarize_width(blocks, changed):
    differences = [[], [], []]
    hit_counts = {w: [] for w in WIDTHS}
    for tasks in blocks:
        cells = [_cell(tasks, changed, w) for w in WIDTHS]
        for w, (k, _) in zip(WIDTHS, cells, strict=True):
            hit_counts[w].append(k)
        for i, (low, high) in enumerate(zip(cells[0][1], cells[1][1], strict=True)):
            if low is not None and high is not None:
                differences[i].append(high-low)
    report = dict(zip(("old", "delivery", "complete_block_work"), map(signed, differences), strict=True))
    return report, hit_counts


def diagnose(plan, report, aggregate):
    """Check the single registered exact probability. Width contrasts are descriptive."""
    if not (report["study"] == plan["study"] == aggregate["study"] == "release-v48-crossed-notes"):
        raise ValueError("Study mismatch")
    groups = _place(plan, report)
    blocks = [tasks for sham, tasks in groups.values() if not sham]
    if len(groups) != aggregate["enrollment"]["admitted"] or len(blocks) != aggregate["enrollment"]["distinct"]:
        raise ValueError("Panel mismatch")
    widths, pooled = {}, []
    for changed, name in ((False, "stable"), (True, "repriced")):
        widths[name], hits = summarize_width(blocks, changed)
        products = Counter()
        delta = 0
        for i, w in enumerate(WIDTHS):
            k = hits[w]
            if changed:
                pooled.extend(k)
            products[w] = sum((a-c)*(b-d) for a, b, c, d in k)
            panel = aggregate["distinct"][f"{name}_{w}"]
            if products[w] != panel["sum_product"]:
                raise ValueError("Inconsistent product")
            delta += (2*i-1)*panel["workflow_minus_facts_old_numerator"]
        if delta != widths[name]["old"]["numerator"]:
            raise ValueError("Wrong width contrast")
        widths[name]["products"] = [products[w] for w in WIDTHS]
    exact = independent_check(pooled)
    primary = aggregate["primary"]
    if ((primary is None) != (exact is None)
            or (primary is not None and any(exact[k] != primary[k] for k in
                ("statistic", "numerator", "denominator", "signal", "pairs", "p")))):
        raise ValueError("Inconsistent primary")
    return dict(primary_support=exact, distinct_width_contrasts=widths)
