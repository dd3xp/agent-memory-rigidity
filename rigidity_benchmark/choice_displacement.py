"""Which choices did the discounted offers displace in v54?

Use the public design and aggregate counts only. No observed individual choices
are loaded or assigned. Arithmetic is conditional on the published margins.
"""
from collections import Counter
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path
from runpy import run_path

from . import breadth54_design as design
from .breadth54_bills import bridge, legal_prices
from .breadth54_score import ARMS, WIDE
from .runner import load

ROOT = Path("research/benchmark-results")
STUDY = ROOT / design.STUDY
PROTOCOL = ROOT.parent / "protocols/better-choices-v54.json"
RELEASE = ROOT / "identification-controls/choice-displacement/counts.json"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


@dataclass(frozen=True)
class Margins:
    """A has old, unique optimum and added choices. B has optimum and discounted choices."""
    old: int
    best: int
    added: int
    best_b: int
    same: int

    @property
    def n(self):
        return self.old + self.best + self.added

    def __post_init__(self):
        require(all(type(x) is int and x >= 0 for x in asdict(self).values()), "Invalid count")
        require(self.best_b <= self.n and self.same <= self.n, "Count exceeds matched size")


@dataclass(frozen=True)
class Flow:
    old_to_best: int
    old_to_discount: int
    best_to_best: int
    best_to_discount: int
    added_to_best: int
    added_to_discount: int
    same_added: int


def possible(m, old_to_best_cap=None):
    """All category counts under these margins, ignoring finer width strata.

    An added choice in A can itself be discounted in B. It may also differ from
    the discount selected in B. Each wide menu has more than one such option.
    """
    cap = m.old if old_to_best_cap is None else old_to_best_cap
    require(type(cap) is int and cap >= 0, "Invalid overlap bound")
    fits = []
    for ob in range(min(m.old, m.best_b, cap) + 1):
        for bb in range(min(m.best, m.best_b - ob) + 1):
            xb = m.best_b - ob - bb
            same_added = m.same - bb
            if xb <= m.added and 0 <= same_added <= m.added - xb:
                fits.append(Flow(ob, m.old - ob, bb, m.best - bb, xb, m.added - xb, same_added))
    return fits


def overlap_cap(facts, old_vs_cheaper_a, cheaper_b):
    """An old-to-best switch in the procedure arm needs at least one witness.

    Either facts already beat old in A, facts switched from old to best, or
    procedure beat facts in B. The three counts can overlap. Facts in A must
    contain only old and best, so exact repeats are precisely retained optima.
    """
    require(facts.added == 0 and possible(facts), "Facts side does not identify retained optima")
    require(all(type(x) is int and 0 <= x <= facts.n for x in (old_vs_cheaper_a, cheaper_b)),
            "Invalid paired count")
    return old_vs_cheaper_a + (facts.best_b - facts.same) + cheaper_b


def check_design(plan, qualification):
    require(design.qualification(plan) == qualification, "Registered design changed")
    checked = 0
    for family in plan["schedule"]:
        encoded = design.base.encode(family, design.base.OLD)
        old = tuple(encoded[k] for k in design.base.GROUPS)
        for changed in (False, True):
            core = {}
            for width in design.WIDTHS:
                a, b = [legal_prices(design.job(family, dict(
                    width=width, changed=changed, split=split)), design.base.GROUPS)
                    for split in (False, True)]
                require(len(a) == width and a.keys() == b.keys(), "Feasible set changed")
                require(a[old] == b[old] == (18 if changed else 12), "Old price changed")
                winner = min(a, key=a.get)
                minimum = 14 if changed and width > 1 else a[old]
                for prices in (a, b):
                    require(prices[winner] == min(prices.values()) == minimum
                            and list(prices.values()).count(minimum) == 1, "Different optimum")
                if width <= 10:
                    require(a == b, "Negative control differs on a legal order")
                    if width == 10:
                        core = a
                else:
                    require(len(core) == 10 and all(a.get(x) == b.get(x) == core[x] for x in core),
                            "Core price changed")
                    extra = Counter((a[x], b[x]) for x in a.keys() - core.keys())
                    half = (width - 10) // 2
                    require(extra == {(19, 16): half, (19, 22): half}, "Wrong added prices")
                checked += 1
    return checked


def matched_counts(a, b, overlap, n):
    """Check the disjoint observed categories before using their margins."""
    require(a["delivered"] == b["delivered"] == overlap["both_delivered"] == n,
            "Cannot use unmatched deliveries")
    m = Margins(a["old"], a["optimal"], a["above_ten"], b["optimal"], overlap["exact_same"])
    require(m.n == n and b["old"] == 0 and b["above_ten"] == n - m.best_b
            and overlap["selected_discounted"] == b["above_ten"], "Incomplete price categories")
    require(a["delivered_work"] == 18*m.old + 14*m.best + 19*m.added
            and b["delivered_work"] == 14*m.best_b + 16*(n - m.best_b), "Price total disagrees")
    return m


def cost_changes(flow):
    """Actual B minus actual A by category, including charges on an unchanged choice."""
    return dict(old=-4*flow.old_to_best - 2*flow.old_to_discount,
                best=2*flow.best_to_discount,
                added=-5*flow.added_to_best - 3*flow.added_to_discount)


def reconcile_bills(margins, complete):
    """Check the two paths from AA to BB without assigning observations to people."""
    aa, ab = complete["price_gaps"][0]
    p, f = (margins[arm] for arm in ARMS)
    require(f.added == 0, "Cannot isolate the repricing of A choices")
    # Each added selection in A changes in price by either -3 or +3 under B.
    up, rem = divmod(ab - aa + 3*p.added, 6)
    require(rem == 0 and 0 <= up <= p.added, "Impossible cross-price total")
    bills = {}
    for arm, m in margins.items():
        original = 18*m.old + 14*m.best + 19*m.added
        repriced = original + 3*(2*up - m.added) if arm == "procedure" else original
        bills[arm] = dict(AA=original, AB=repriced, BA=14*m.best_b + 19*(m.n - m.best_b),
                          BB=14*m.best_b + 16*(m.n - m.best_b))
    delta = {k: bills["procedure"][k] - bills["facts"][k] for k in ("AA", "AB", "BA", "BB")}
    matrix = [[delta["AA"], delta["AB"]], [delta["BA"], delta["BB"]]]
    require(matrix == complete["price_gaps"] and bridge(matrix) == complete["decomposition"],
            "Paired billing mismatch")
    return dict(by_arm=bills, gaps=delta, bridge=bridge(matrix),
                procedure_added_at_a_discounted_in_b=p.added - up,
                price_first=dict(price=ab - aa, choice=delta["BB"] - ab),
                choice_first=dict(choice=delta["BA"] - aa, price=delta["BB"] - delta["BA"]))


def summarize(cells, billing):
    """Only the changed wide stratum admits the decomposition used here."""
    rows = [r for r in cells if r["changed"] and r["width"] in WIDE]
    expected = {(w, split) for w in WIDE for split in (False, True)}
    require(len(rows) == len(expected) and {(r["width"], r["split"]) for r in rows} == expected
            and billing["changed"] and tuple(billing["widths"]) == WIDE,
            "Wrong matched stratum")
    n = billing["opportunities"]
    require(n == billing["complete"] and all(r["joint"] == r["n"] for r in rows),
            "Require four deliveries per opportunity")
    totals = {}
    for split in (False, True):
        for arm in ARMS:
            totals[split, arm] = sum((Counter(r[arm]) for r in rows if r["split"] == split), Counter())
    margins = {k: matched_counts(totals[False, k], totals[True, k], billing["arms"][k], n)
               for k in ARMS}
    witnesses = dict(old_vs_cheaper_a=totals[False, "procedure"]["old_vs_cheaper"],
                     cheaper_b=totals[True, "procedure"]["lower"])
    cap = overlap_cap(margins["facts"], **witnesses)
    bills = reconcile_bills(margins, billing)
    arms = {}
    for arm, m in margins.items():
        alone = possible(m)
        compatible = possible(m, cap) if arm == "procedure" else alone
        require(len(compatible) == 1, "The published counts do not force a unique table")
        flow, prices = compatible[0], bills["by_arm"][arm]
        changes = cost_changes(flow)
        require(sum(changes.values()) == prices["BB"] - prices["AA"], "Unreconciled costs")
        if arm == "procedure":
            require(flow.same_added <= bills["procedure_added_at_a_discounted_in_b"],
                    "A retained choice must actually receive a discount")
        arms[arm] = dict(margins=asdict(m), arm_only=[asdict(f) for f in alone],
                         resolved=asdict(flow), work_change=changes,
                         change_at_fixed_b=prices["BB"] - prices["AB"])
    return dict(opportunities=n, arms=arms, bills=bills,
                bound=dict(**witnesses, facts_old_to_best=margins["facts"].best_b - margins["facts"].same,
                           procedure_old_to_best_cap=cap))


def reference_cells(data):
    """Keep stable, single and ten-solution denominators and charges separate."""
    controls = []
    for changed in (False, True):
        for widths in ((1,), (10,), WIDE):
            if changed and widths == WIDE:
                continue
            rows = [c for c in data["cells"] if c["changed"] == changed and c["width"] in widths]
            out = dict(changed=changed, widths=list(widths), offers_per_arm=sum(c["n"] for c in rows))
            for arm in ARMS:
                out[arm] = {k: sum(c[arm][k] for c in rows)
                            for k in ("delivered", "rejected", "absent", "failure_work", "old", "optimal")}
            if widths != (1,):
                paired = next(b for b in data["billing"]
                              if b["changed"] == changed and tuple(b["widths"]) == widths)
                out.update(four_delivered=paired["complete"], opportunities=paired["opportunities"],
                           matched=paired["arms"])
            controls.append(out)
    return controls


def synthesize():
    protocol = load(PROTOCOL)
    for key, path in (("plan", STUDY/"plan.json"), ("qualification", STUDY/"qualification.json"),
                      ("design", Path(design.__file__)), ("tariff", Path(design.__file__).with_name(
                          "pick_cheaper_additions.py"))):
        require(sha256(path.read_bytes()).hexdigest() == protocol[key + "_sha256"], "Source changed")
    qualification = load(STUDY/"qualification.json")
    checked = check_design(load(STUDY/"plan.json"), qualification)
    data = load(STUDY/"aggregates.json")
    registered = run_path(str(STUDY/"check_tables.py"))["check"](data)
    require(data["admissions"] == qualification["histories"], "Unexpected enrollment")
    selected = next(b for b in data["billing"] if b["changed"] and tuple(b["widths"]) == WIDE)
    return dict(post_hoc=True, model_calls=0, study=design.STUDY, registered=registered,
                histories=data["admissions"], tariff_pairs_checked=checked,
                widths=list(WIDE), matched=summarize(data["cells"], selected),
                controls=reference_cells(data))


if __name__ == "__main__":
    if synthesize() != load(RELEASE):
        raise SystemExit("Displacement audit mismatch")
    print("verified v54 public counts, transitions and charges")
