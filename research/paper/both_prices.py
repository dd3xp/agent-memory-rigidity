"""Both-price delivery on the public v64 tables, without individual responses."""

from dataclasses import asdict, dataclass
import json
from pathlib import Path

from rigidity_benchmark.awm64_window_public import verify_summary

SOURCE = Path(__file__).resolve().parents[1] / "benchmark-results" / "release-v64-awm-main"
FACTS, SELF, LM, RULE = ARMS = ("facts", "procedure", "awm_lm", "awm_rule")
METHODS = ARMS[1:]
WIDTHS = ("2", "8", "16")
N = 32


def check(ok):
    if not ok:
        raise ValueError("The supplied counts do not support this v64 deduction")


@dataclass(frozen=True)
class Outcomes:
    low: int
    costly_old: int
    other: int
    rejected: int
    unknown: int

    def __post_init__(self):
        counts = tuple(asdict(self).values())
        check(all(type(x) is int and x >= 0 for x in counts) and sum(counts) == N)


def outcomes(row, price, prefix=""):
    low = row[prefix + "optimal"]
    delivered = row[prefix + "delivered"]
    old = row[prefix + "old"]
    check(price in ("stable", "changed") and row[prefix + "absent"] == 0)
    if price == "stable":
        check(old == low)
    check(0 <= old <= delivered <= row["n"] <= N)
    costly = old if price == "changed" else 0
    return Outcomes(low, costly, delivered - low - costly, row["n"] - delivered, N - row["n"])


def read_cells(complete, partial):
    """Use intact comparators for the facts margins at both permanent gaps."""
    panels = {}
    for w in WIDTHS:
        one, two = {}, {}
        for price in ("stable", "changed"):
            key = f"{w}-{price}"
            cell = complete["scientific"]["assigned"]["cells"][key]
            check(cell["n"] == N)
            one[price] = {a: outcomes(dict(v, n=N), price) for a, v in cell["totals"].items()}
            comparisons = {a: partial["methods"][a]["by_setting"][key] for a in METHODS}
            references = {outcomes(v, price, "facts_") for v in comparisons.values() if v["n"] == N}
            check(len(references) == 1)
            two[price] = {a: outcomes(v, price, "memory_") for a, v in comparisons.items()}
            two[price][FACTS] = references.pop()
            if price == "changed":
                one["contrasts"] = cell["versus_facts"]
                two["contrasts"] = comparisons
        panels[w] = one, two
    return tuple({w: panels[w][i] for w in WIDTHS} for i in (0, 1))


def shared_changed(facts, memory, contrast):
    """Subtract unequal bills and provable high ties from joint deliveries."""
    more, less = contrast["higher"], contrast["lower"]
    tied_old = memory.costly_old - contrast["to_old"]
    # A lower memory bill needs nonoptimal facts. A higher one needs nonoptimal memory.
    # If any extra nonoptimal ties remain possible, refuse a point estimate.
    upper = min(facts.costly_old + facts.other - less, memory.costly_old + memory.other - more)
    check(tied_old == upper and 0 <= tied_old <= min(facts.costly_old, memory.costly_old))
    common = contrast["joint"] - more - less - tied_old
    check(max(0, facts.low + memory.low - N) <= common <= min(facts.low, memory.low))
    return common


def disjoint_check(assigned, joint, failures):
    """Equality in the union bound forces every deficit to occur separately."""
    check(0 <= joint <= assigned and all(x >= 0 for x in failures))
    check(assigned - joint == sum(failures))


def reference_scores(panel, shared_rule):
    """For each model, four deficits exactly exhaust the facts/rule complement."""
    disjoint_check(N * len(WIDTHS), shared_rule, [
        N - cell[p][a].low for cell in panel.values()
        for p in ("stable", "changed") for a in (FACTS, RULE)
    ])
    return {w: {a: c["stable"][a].low + c["changed"][a].low - N for a in (FACTS, RULE)}
            for w, c in panel.items()}


def complete_counts(panel, cross):
    """The only unresolved overlap is a stable rejection versus costly reuse."""
    shared = {w: {a: cross[w]["compared"][a]["both_adjust"] for a in METHODS} for w in WIDTHS}
    refs = reference_scores(panel, sum(row[RULE] for row in shared.values()))
    scores = {}
    for w, cell in panel.items():
        s, c = cell["stable"], cell["changed"]
        tr = cross[w]["compared"]
        check(all(t["total"] == N for t in tr.values()))
        check(shared[w][RULE] == refs[w][FACTS] + refs[w][RULE] - N)
        check(all(x.unknown == 0 for x in (*s.values(), *c.values())))
        # All repriced non-deliveries appear inside the common stable optimum.
        check(c[LM].rejected == N - c[LM].low)
        check(tr[LM]["miss"] == c[LM].rejected + c[FACTS].rejected)
        lm = s[LM].low - c[LM].rejected
        check(c[SELF].low + c[SELF].costly_old == N)
        repeated = tr[SELF]["harm"] + tr[SELF]["both_repeat"]
        low = max(0, s[SELF].low + c[SELF].low - N)
        high = min(s[SELF].low - repeated, c[SELF].low)
        scores[w] = {a: (n, n) for a, n in refs[w].items()}
        scores[w][LM] = (lm, lm)
        scores[w][SELF] = (low, high)
    return scores, shared


def check_rescues(panel, transitions, shared_screen, outside_facts):
    """Certify that every arm achieves both prices on every facts deficit."""
    # Among complete sheets with optimal facts at both prices, the only other
    # requirements here are stable memory success and known changed answers.
    # Their deficits plus facts deficits fill the entire complement exactly.
    excluded = [outside_facts]
    for cell in panel.values():
        check(not cell["stable"][FACTS].unknown and not cell["changed"][FACTS].unknown)
        for a in METHODS:
            check(cell["stable"][a].unknown + cell["changed"][a].unknown <= 1)
            excluded.extend((N - cell["stable"][a].low, cell["changed"][a].unknown))
    disjoint_check(N * len(WIDTHS), shared_screen, excluded)

    for a in METHODS:
        # Each changed rejection lies inside common stable success. Each
        # expensive delivery requires higher cost than facts and perfect
        # stable facts in its width. Hence no loss on a facts deficit.
        check(transitions[a]["miss"] == sum(c["changed"][a].rejected for c in panel.values()))
        for c in panel.values():
            f, m = c["changed"][FACTS], c["changed"][a]
            contrast = c["contrasts"][a]
            check(f.rejected == f.costly_old == m.costly_old == 0)
            check(contrast["lower"] == f.other and contrast["higher"] == m.other)
            check(not m.other or c["stable"][FACTS].low == N)


def partial_counts(panel, partial, tables):
    """Account for both unknowns without assigning them a response."""
    transitions = {a: partial["methods"][a]["transitions"] for a in METHODS}
    refs = reference_scores(panel, transitions[RULE]["both_adjust"])
    outside = sum(N - r[FACTS] for r in refs.values())
    check_rescues(panel, transitions, partial["joint"]["shared_stable_facts_adjusted"], outside)
    shared = {w: {} for w in WIDTHS}
    scores = {w: {FACTS: (r[FACTS], r[FACTS])} for w, r in refs.items()}
    for a in METHODS:
        # All four orders outside dual facts success were confirmed for a.
        target = transitions[a]["both_adjust"] + outside
        ranges = {w: (max(0, c["stable"][a].low + c["changed"][a].low - N),
                      min(c["stable"][a].low, c["changed"][a].low))
                  for w, c in panel.items()}
        for w, (lo, hi) in ranges.items():
            least = max(lo, target - sum(pair[1] for k, pair in ranges.items() if k != w))
            most = min(hi, target - sum(pair[0] for k, pair in ranges.items() if k != w))
            check(least == most)
            scores[w][a] = (least, most)
            shared[w][a] = least - (N - refs[w][FACTS])
            check(shared[w][a] <= tables[a]["widths"][w]["stable_best_delivered"])
            if a == RULE:
                check(least == refs[w][RULE])
        check(sum(x[a] for x in shared.values()) == transitions[a]["both_adjust"])
    return scores, shared


def paired(n, fact, low, high, common):
    """A one-sided confirmation includes cases where the other response is unknown."""
    check(0 <= common <= min(fact, low) and low <= high <= n)
    check(fact + high - common <= n)
    return dict(shared_low=common, extra_confirmed=[low - common, high - common],
                facts_only_confirmed=fact - common)


def screened(rows, selected, partial):
    """Partition confirmed wins into those inside and outside the original screen."""
    facts = rows[FACTS]["changed"]
    for a, tr in selected.items():
        k = tr["common_stable"]
        row = rows[a]
        paired_rows = row["versus_facts"]
        joint = tr["both_adjust"]
        check(tr["total"] == k + tr["outside"] == sum(facts.values()) - row["incomplete"])
        check(joint == paired_rows["both"]["shared_low"])
        check(k == sum(tr[t] for t in ("both_adjust", "both_repeat", "miss", "harm", "benefit", "other")))
        if partial:
            # partial_counts proves all facts deficits were dual memory successes.
            gain = sum(facts[x] for x in ("other", "rejected", "costly_old"))
            loss = k - joint - gain
        elif a == SELF:
            # All returned self proposals were old or optimal when repriced.
            gain = k - tr["harm"] - tr["both_repeat"] - joint
            loss = tr["harm"]
        else:
            # All repriced AWM failures were rejections in the common stable set.
            changed = row["changed"]
            check(changed["low"] + changed["rejected"] == sum(facts.values()))
            check(tr["miss"] == facts["rejected"] + changed["rejected"])
            gain = k - changed["rejected"] - joint
            loss = paired_rows["changed"]["facts_only_confirmed"]
        extra = [x - gain for x in paired_rows["both"]["extra_confirmed"]]
        only = paired_rows["both"]["facts_only_confirmed"] - loss
        check(min(gain, loss, only, *extra) >= 0 and joint + gain + loss <= k)
        check(only + max(extra) <= tr["outside"] + row["incomplete"])
        paired_rows["screened"] = dict(eligible=k, memory_low=joint + gain, facts_low=joint + loss,
                                       memory_only=gain, facts_only=loss)
        paired_rows["excluded"] = dict(extra_confirmed=extra, facts_only_confirmed=only)


def describe(panel, scores, shared, selected, *, partial):
    def summarize(keys):
        n = N * len(keys)
        out = {}
        for arm in ARMS:
            counts = {}
            for price in ("stable", "changed"):
                rows = [asdict(panel[w][price][arm]) for w in keys]
                counts[price] = {k: sum(row[k] for row in rows) for k in rows[0]}
            s, c = counts["stable"], counts["changed"]
            unknown = s["unknown"] + c["unknown"]
            lo, hi = [sum(scores[w][arm][i] for w in keys) for i in (0, 1)]
            check(0 <= lo <= hi <= min(s["low"], c["low"]))
            check(lo >= s["low"] + c["low"] - n)
            row = dict(**counts, both_confirmed=[lo, hi], incomplete=unknown,
                       both_possible=[lo, min(hi + unknown, n)])
            if arm != FACTS:
                f = out[FACTS]
                together = sum(shared[w][arm] for w in keys)
                current = sum(shared_changed(panel[w]["changed"][FACTS], panel[w]["changed"][arm],
                                             panel[w]["contrasts"][arm]) for w in keys)
                row["versus_facts"] = dict(
                    changed=paired(n, f["changed"]["low"], c["low"], c["low"], current),
                    both=paired(n, f["both_confirmed"][0], lo, hi, together))
            out[arm] = row
        return dict(assigned=n, arms=out)

    result = summarize(WIDTHS)
    screened(result["arms"], selected, partial)
    result.update(common_stable=selected, widths={w: summarize([w]) for w in WIDTHS})
    return result


def calculate():
    full = json.loads((SOURCE / "main-aggregates.json").read_bytes())["models"]["gemini-3.5-flash-lite"]
    partial = json.loads((SOURCE / "three-window-aggregates.json").read_bytes())
    tables = json.loads((SOURCE / "three-window-tables.json").read_bytes())
    verify_summary(partial)
    check(full["complete"] and partial["unknown"] == tables["unknown"] == 2)
    full_cells, partial_cells = read_cells(full, partial)
    cross = full["price_response"]["assigned"]
    keys = ("total", "common_stable", "both_adjust", "both_repeat", "miss", "harm", "benefit",
            "outside", "other")
    selected = {a: {k: sum(cross[w]["compared"][a][k] for w in WIDTHS) for k in keys}
                for a in METHODS}
    return dict(
        gemini35=describe(full_cells, *complete_counts(full_cells, cross), selected, partial=False),
        gemini31=describe(partial_cells, *partial_counts(partial_cells, partial, tables["methods"]),
                          {a: partial["methods"][a]["transitions"] for a in METHODS}, partial=True))


if __name__ == "__main__":
    print(json.dumps(calculate(), sort_keys=True, indent=2))
