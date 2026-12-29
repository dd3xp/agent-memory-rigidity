"""Separate paired and all-returned environmental charges using public v64 totals."""
from dataclasses import dataclass
import json

from rigidity_benchmark.awm64_window_public import HOLE, METHODS, SETTINGS, verify_summary
from research.paper.delivery_tradeoff import ARMS, RESULTS, main_panels, require

SOURCE = RESULTS / "release-v64-awm-main"


@dataclass(frozen=True)
class Account:
    observed: int
    delivered: int
    paid: int
    failed_bill: int

    @property
    def missed(self):
        # Count only observed non-deliveries. An unknown slot is never a miss.
        return self.observed - self.delivered


def sum_accounts(items):
    rows = list(items)
    return Account(*(sum(getattr(row, key) for row in rows)
                     for key in ("observed", "delivered", "paid", "failed_bill")))


def charge_outside_joint(minimum, delivered, optimal, joint, joint_bill):
    """Only accept a uniquely determined one-sided delivery bill.

    A nonoptimal delivery costs an even premium from 2 through 12. Enumerate
    possible numbers inside the joint block. Never assume every unmatched
    delivery was optimal. On a forced route all deliveries must be optimal.
    """
    require(0 <= optimal <= delivered and 0 <= joint <= delivered)
    outside = delivered - joint
    extra = joint_bill - minimum * joint
    require(extra >= 0 and extra % 2 == 0)
    possible = set()
    for bad_inside in range(joint + 1):
        bad_outside = delivered - optimal - bad_inside
        if 0 <= bad_outside <= outside and 2 * bad_inside <= extra <= 12 * bad_inside:
            premiums = range(2 * bad_outside, 12 * bad_outside + 1, 2)
            possible.update(outside * minimum + d for d in premiums)
    require(len(possible) == 1)
    return possible.pop()


def matched_account(setting, record, side):
    def field(key):
        return record[f"{side}_{key}"]

    n, delivered, optimal = record["n"], field("delivered"), field("optimal")
    require(field("absent") == 0 and delivered <= n)
    if setting.startswith("1-"):
        require(delivered == optimal)
    minimum = 34 if setting == "1-changed" else 22
    only = charge_outside_joint(minimum, delivered, optimal, record["joint"], field("joint_bill"))
    paid = field("joint_bill") + only + field("failed_bill")
    return Account(n, delivered, paid, field("failed_bill"))


def comparison(left, right, both, common_gap):
    require(left.observed == right.observed)
    require(max(0, left.delivered + right.delivered - left.observed)
            <= both <= min(left.delivered, right.delivered))
    reject_gap = right.failed_bill - left.failed_bill
    return dict(paired=left.observed, both=both, gained=right.delivered - both,
                lost=left.delivered - both, joint_gap=common_gap,
                one_sided_gap=right.paid - left.paid - common_gap - reject_gap,
                rejection_gap=reject_gap)


def three_periods(data, published):
    """The facts rows overlap. Recover the complete reference exactly once."""
    verify_summary(data)
    require(published["protocol"] == "v64-main31-paper-tables")
    require(published["observed"] == data["observed"] == 1022 and
            published["unknown"] == data["unknown"] == 2)
    cells, matches = {}, {}
    for setting in SETTINGS:
        reference = set()
        cells[setting], matches[setting] = {}, {}
        for arm in METHODS:
            row = data["methods"][arm]["by_setting"][setting]
            a = matched_account(setting, row, "facts")
            b = matched_account(setting, row, "memory")
            require(a.observed == 32 - int(HOLE[arm] == setting))
            if a.observed == 32:
                reference.add(a)
            cells[setting][arm] = b
            matches[setting][arm] = comparison(a, b, row["joint"], row["excess"])
        require(len(reference) == 1)
        cells[setting]["facts"] = reference.pop()
    for arm in METHODS:
        contrast = data["methods"][arm]["changed_multi"]
        bills = published["methods"][arm]["bills"]
        require(all(bills[k] == contrast[k] for k in bills if k != "mean_difference"))
        require(bills["mean_difference"] == [bills["excess"], bills["joint"]])
    require(sum(a.observed for row in cells.values() for a in row.values()) == data["observed"])
    return cells, matches


def complete(data):
    """Charge partitions include the fees on rejected submissions."""
    main_panels(data)
    branch = data["models"]["gemini-3.5-flash-lite"]
    cells, matches = {}, {}
    for key in SETTINGS:
        block = branch["scientific"]["assigned"]["cells"][key]
        totals = block["totals"]
        require(block["n"] == 32 and set(totals) == set(ARMS))
        cells[key], matches[key] = {}, {}
        for arm in METHODS:
            left, right, left_only, right_only, left_rej, right_rej = branch["game_bills"][key][arm]
            for name, joint, single, refused in (
                ("facts", left, left_only, left_rej), (arm, right, right_only, right_rej)
            ):
                t = totals[name]
                require(t["absent"] == 0 and t["price"] == joint + single + refused)
                if key.startswith("1-"):
                    price = 34 if key == "1-changed" else 22
                    require(t["optimal"] == t["delivered"] and
                            joint + single == price * t["delivered"])
                account = Account(32, t["delivered"], t["price"], refused)
                require(cells[key].setdefault(name, account) == account)
            pair = block["versus_facts"][arm]
            require(right - left == pair["excess"])
            matches[key][arm] = comparison(cells[key]["facts"], cells[key][arm],
                                            pair["joint"], pair["excess"])
    return cells, matches


def accounts():
    def get(name):
        return json.loads((SOURCE / name).read_bytes())

    return {
        "3.1": three_periods(get("three-window-aggregates.json"), get("three-window-tables.json")),
        "3.5": complete(get("main-aggregates.json")),
    }
