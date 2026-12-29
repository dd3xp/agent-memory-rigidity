"""Compare repeated rollup jobs using anonymous frequencies, never trial records."""
from collections import Counter
from itertools import count, product
import json
from random import Random

from research.paper.bill_transfer import load, margins
from research.paper.bill_warning import BITS, layouts, schedule_counts
from research.paper.forced_accounts import SOURCE, require
from research.paper.retest_disagreement import comparison, load_reports
from research.paper.selective_memory import F, P
from rigidity_benchmark import awm64_design as design
from rigidity_benchmark import openness47_design as jobs

WIDTHS = (2, 8, 16)
LOW, MID, HIGH = BITS
ENDS = LOW | HIGH
N = 32


def frequencies(layout):
    """Collapse the observable warning bit, keeping the harm bits only."""
    out = Counter()
    for (harm, _), n in layout.items():
        out[harm] += n
    return +out


def allocations(n, room):
    """Bounded weak compositions of a row total."""
    if not room:
        if n == 0:
            yield ()
        return
    for x in range(max(0, n - sum(room[1:])), min(n, room[0]) + 1):
        for tail in allocations(n - x, room[1:]):
            yield (x,) + tail


def pairings(first, second):
    """All nonnegative integer tables, one per distinct frequency coupling."""
    for hist in (first, second):
        require(all(k in range(8) and type(n) is int and n > 0 for k, n in hist.items()))
    require(sum(first.values()) == sum(second.values()) > 0)
    rows = sorted(first, key=first.get)
    cols = sorted(second)

    def fill(i, room):
        if i == len(rows):
            require(not any(room))
            yield ()
            return
        x = rows[i]
        for part in allocations(first[x], room):
            row = tuple((x, y, n) for y, n in zip(cols, part, strict=True) if n)
            left = tuple(a - b for a, b in zip(room, part, strict=True))
            for tail in fill(i + 1, left):
                yield row + tail

    yield from fill(0, tuple(second[k] for k in cols))


def profile(table):
    def total(fn):
        return sum(n * fn(x, y) for x, y, n in table)

    return dict(
        changed_sheets=total(lambda x, y: x != y),
        changed_jobs=total(lambda x, y: (x ^ y).bit_count()),
        retained_jobs=total(lambda x, y: (x & y).bit_count()),
        new_jobs=total(lambda x, y: (y & ~x).bit_count()),
        lost_jobs=total(lambda x, y: (x & ~y).bit_count()),
        shared_affected=total(lambda x, y: bool(x and y)),
        shared_multi=total(lambda x, y: min(x.bit_count(), y.bit_count()) >= 2),
        shared_triples=total(lambda x, y: x == y == 7),
        shared_double_ends=total(lambda x, y: x & y & ENDS == ENDS),
        lost_both_ends=total(lambda x, y: x & ~y & ENDS == ENDS),
        affected_with_new_pattern=total(lambda x, y: bool(y and x != y)),
        triple_to_mid_only=total(lambda x, y: x == 7 and y == MID),
    )


def bounds(profiles):
    return {k: [min(p[k] for p in profiles), max(p[k] for p in profiles)]
            for k in profiles[0]}


def inputs():
    a = load("counts.json")
    changed = {c["width"]: c for c in a["cells"] if c["changed"] and c["width"] > 1}
    require(len(a["cells"]) == 8)
    first = frequencies(margins(changed, load("recurrence.json")))
    raw = json.loads((SOURCE / "main-aggregates.json").read_bytes())
    require(raw["study"] == SOURCE.name and raw["synthetic"] is False)
    branch = raw["models"][design.MODELS["main35"]]
    _, _, possible = layouts(raw)
    second = frequencies(possible[0])
    require(all(frequencies(f) == second for f in possible))
    return a, branch, first, second

def counts_by_width(hist):
    return [sum(n for mask, n in hist.items() if mask & bit) for bit in BITS]


def job_order(sequence, arms):
    require(len(sequence) == 8 * len(arms))
    jobs = []
    for start in range(0, len(sequence), len(arms)):
        block = sequence[start:start + len(arms)]
        require({x["arm"] for x in block} == set(arms))
        keys = {(x["width"], x["changed"]) for x in block}
        require(len(keys) == 1)
        jobs.append(keys.pop())
    require(set(jobs) == set(product((1,) + WIDTHS, (False, True))))
    return jobs


def design_check():
    """Check the pinned design and the v64 copier, never recover the arm shuffle."""
    plan = design.replica()
    require(design.MODELS["main35"] == jobs.SOURCE)
    qual = jobs.qualification(plan)
    require(qual == load("qualification.json") and qual["candidate_histories"] == N)
    # Shuffle arms using an arbitrary test seed. The held-out job order
    # comes exclusively from the v47 plan, independently of this draw.
    copied = design._main(plan, Random(0), count().__next__)
    for old, new in zip(plan["schedule"], copied, strict=True):
        order = job_order(old["sequence"], (F, P))
        require(order == job_order(new["sequence"], design.ARMS))
        for i in range(2):
            require(jobs.task(old, old=i) == jobs.task(new, old=i))
        for w, c in order:
            item = dict(width=w, changed=c)
            require(jobs.task(old, item=item) == jobs.task(new, item=item))
    orders = schedule_counts()
    require(len(orders) == 6)
    return dict(sheets=N, practices=qual["jobs"] - qual["held_out"],
                held_out=qual["held_out"], changed_multi=N * len(WIDTHS),
                order_histogram_sorted=sorted(orders.values()),
                arms=[2, len(design.ARMS)], model=jobs.SOURCE)


def contrast(tables):
    """Condition on total overlap of the three-harm group."""
    profiles = [profile(t) for t in tables]
    groups = sorted({p["shared_triples"] for p in profiles})
    frontier = {}
    for i in groups:
        subset = [p for p in profiles if p["shared_triples"] == i]
        frontier[str(i)] = {k: min(p[k] for p in subset)
                            for k in ("new_jobs", "changed_jobs", "changed_sheets")}
    subset = [p for p in profiles if p["new_jobs"] == 0]
    require(bool(subset))  # Specific to these two releases.
    return dict(distinct_tables=len(profiles), ranges=bounds(profiles),
                lower_by_shared_triples=frontier,
                no_new_jobs={k: v for k, v in bounds(subset).items()
                             if k in ("shared_triples", "triple_to_mid_only", "changed_sheets")})


def minimum_overlap(a, b):
    require(0 <= a <= N and 0 <= b <= N)
    return max(0, a + b - N)


def controls(a, branch, first, second, ranges):
    """One-sided lower bounds. No claim that nuisance margins can align freely."""
    enrolled = a["enrollment"]
    require(enrolled["admitted"] == enrolled["valid_writes"] == N)
    require(enrolled["matched_pairs"] == 8 * N)
    require(enrolled["deliveries_0_1_2"] == [0, 1, N - 1])
    science = branch["scientific"]
    require(science["assigned"]["writers"] == science["joint_memory"]["writers"] == N)
    require(branch["support"]["observed"] == N * 8 * len(design.ARMS))
    response = branch["price_response"]
    orig = {c["width"]: c for c in a["cells"] if not c["changed"]}
    require(set(WIDTHS) <= orig.keys() and all(c["n"] == N for c in orig.values()))
    left, right = counts_by_width(first), counts_by_width(second)
    equal_best, facts_exceptions, flips, full, stable_full = [], [], [], [], []
    for w, h, k in zip(WIDTHS, left, right, strict=True):
        row = science["assigned"]["cells"][f"{w}-changed"]
        facts, proc = row["totals"][F], row["totals"][P]
        require(row["n"] == proc["delivered"] == proc["optimal"] + proc["old"] == N)
        require(row["versus_facts"][P]["optimal_to_old"] == k)
        # In v64 every procedure answer is A or B. Of facts B, exactly
        # k are opposite A, so all other facts B are opposite B.
        both_b = facts["optimal"] - k
        equal_best.append(both_b)
        facts_exceptions.append(N - facts["optimal"])
        flips.append(minimum_overlap(h, both_b))
        # Each round has one history without two practice successes.
        # In v64 the strict subgroup also requires all memories, observed
        # for everyone. The removed sheet has A/A stable and B/B changed.
        all_rows, complete = [response[key][str(w)]["compared"][P] for key in
                              ("assigned", "both_practices_and_all_memories")]
        require((all_rows["total"], complete["total"]) == (N, N - 1))
        require(all_rows["both_adjust"] == complete["both_adjust"] + 1)
        require(1 <= all_rows["both_adjust"] <= both_b)
        if w == 2:
            require(all_rows["common_stable"] == orig[w]["arms"][F]["old"] == N)
            require(all_rows["harm"] == k and orig[w]["arms"][P]["old"] == N)
        full.append(minimum_overlap(max(0, h - 1), both_b - 1))
        # Also insist on original-price A/A in both rounds. v47 releases
        # no joint stable/changed margin, so subtract all possible misses.
        excluded = sum(N - orig[w]["arms"][arm]["old"] for arm in (F, P))
        stable_full.append(minimum_overlap(max(0, h - 1 - excluded), complete["both_adjust"]))
    lost = ranges["lost_both_ends"][0]
    return dict(
        both_practices_min_sheets=N - 2,
        v64_both_best=equal_best,
        min_procedure_A_to_B_facts_B=flips,
        min_also_both_practices=full,
        min_also_both_practices_and_both_stable_A=stable_full,
        min_sheets_changed_with_both_practices=max(0, ranges["changed_sheets"][0] - 2),
        min_sheets_lost_both_ends_with_both_practices=max(0, lost - 2),
        min_sheets_flipped_both_ends_facts_B=max(0, lost - facts_exceptions[0] - facts_exceptions[2]),
    )


def same_input_check(first, second):
    """v65 original appearance only. Keep the reanswer outside the main comparison."""
    retest, transitions = load_reports()
    t = transitions[comparison(P, F)]
    old, new = t["earlier_loss"], t["later_loss"]
    procedure = retest["choices"][P]
    require(old == t["repeated"] == counts_by_width(second)[0])
    require(procedure["original"]["table"][0][0] == N)
    # Every later procedure A is already accounted for by a strict switch.
    require(new == sum(row[0] for row in procedure["repriced"]["table"]))
    origins = t["origins"]
    require(new == old + origins["both_adjust"] + origins["both_repeat"])
    return dict(width=2, harm_v47_v64_v65=[counts_by_width(first)[0], old, new],
                persisted=old, new_from_both_B=origins["both_adjust"],
                new_from_both_A=origins["both_repeat"])


def calculate():
    study = design_check()
    a, b, first, second = inputs()
    joint = contrast(pairings(first, second))
    return dict(
        design=study, widths=list(WIDTHS),
        harm_by_width=[counts_by_width(first), counts_by_width(second)],
        harm_patterns={f"{k:03b}": [first[k], second[k]] for k in sorted(first | second)},
        coupling=joint,
        controls=controls(a, b, first, second, joint["ranges"]),
        two_solution_retest=same_input_check(first, second),
    )


if __name__ == "__main__":
    print(json.dumps(calculate(), indent=2, sort_keys=True))
