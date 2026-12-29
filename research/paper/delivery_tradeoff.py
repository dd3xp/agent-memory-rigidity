"""Post-study delivery-loss sensitivity. Use only the released aggregate data."""
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
import json

from research.rollup_order_public import decode
from research.rollup_order_review import review

RESULTS = Path(__file__).resolve().parents[1] / "benchmark-results"
ARMS = ("facts", "procedure", "awm_rule", "awm_lm")
WIDTHS = (2, 8, 16)


def require(ok):
    if not ok:
        raise ValueError("Check coverage or costs in the anonymous release")


@dataclass(frozen=True)
class Loss:
    bill: int
    unfilled: int

    def at(self, penalty):
        if penalty < 0:
            raise ValueError("The additional penalty cannot be negative")
        return self.bill + self.unfilled * penalty

    def __sub__(self, other):
        return Loss(self.bill - other.bill, self.unfilled - other.unfilled)


def threshold(stable, changed, share):
    """Smallest penalty for a tie when a positive penalty can favor self-writing."""
    if not 0 <= share <= 1:
        raise ValueError("Out-of-range share of changed-price orders")
    share = Fraction(share)
    base = stable.bill * (1 - share) + changed.bill * share
    slope = stable.unfilled * (1 - share) + changed.unfilled * share
    require(base >= 0)
    return None if slope >= 0 else -base / slope


def main_panels(data):
    require(data["synthetic"] is False and data["study"] == "release-v64-awm-main")
    # The original combined batch is incomplete. Use the complete 3.5 arm only.
    m = data["models"]["gemini-3.5-flash-lite"]
    a = m["scientific"]["assigned"]
    require(m["complete"] is True and a["writers"] == 32)
    require(m["support"]["unknown"] == m["support"]["unopened"] == 0)
    panels = {}
    for price in ("stable", "changed"):
        bills = dict.fromkeys(ARMS, 0)
        done = dict.fromkeys(ARMS, 0)
        for width in WIDTHS:
            name = f"{width}-{price}"
            c = a["cells"][name]
            require(c["n"] == 32 and set(c["totals"]) == set(ARMS))
            for arm, values in c["totals"].items():
                require(values["absent"] == 0 and 0 <= values["optimal"] <= values["delivered"] <= 32)
                bills[arm] += values["price"]
                done[arm] += values["delivered"]
                if arm == "facts":
                    continue
                # Both deliver, only one side delivers, and fees on unfilled orders.
                left, right, left_only, right_only, left_lost, right_lost = m["game_bills"][name][arm]
                ref = c["totals"]["facts"]
                require(left + left_only + left_lost == ref["price"])
                require(right + right_only + right_lost == values["price"])
                require(right - left == c["versus_facts"][arm]["excess"])
                require(values["delivered"] - ref["delivered"] == c["versus_facts"][arm]["delivery_gain"])
        panels[price] = {k: Loss(bills[k], 32 * len(WIDTHS) - done[k]) for k in ARMS}
    return panels


def layout_contrast(raw):
    """New histories, changed price only. Never add these orders to v64."""
    s = review(decode(raw, synthetic=False)["data"])["science"]
    require(s["eligible"] == 36 and s["observed"] == 432)
    price = s["procedure"]["prices"]["changed"]

    def loss(place):
        c = price["cells"][place]
        misses = c["counts"]["rejected"] + c["counts"]["absent"]
        return Loss(c["delivered_cost"] + c["rejected_cost"], misses)

    saving = loss("early") - loss("near")
    move = price["moves"]["early-near"]
    require(saving == Loss(move["base_saved"], move["more_delivered"]))
    return saving


def main():
    a = RESULTS / "release-v64-awm-main" / "main-aggregates.json"
    b = RESULTS / "release-v69-rollup-order" / "summary.json"
    panels = main_panels(json.loads(a.read_bytes()))
    for price, cells in panels.items():
        print(price, {name: (c.bill, c.unfilled) for name, c in cells.items()})
    stable, changed = (p["procedure"] - p["facts"] for p in (panels["stable"], panels["changed"]))
    require(stable == Loss(0, 1) and changed == Loss(196, -2))
    for q in (Fraction(0), Fraction(1, 3), Fraction(1, 2), Fraction(1)):
        print("Changed share", q, "threshold", threshold(stable, changed, q))
    saving = layout_contrast(b.read_bytes())
    require(saving == Loss(98, 1))
    print("v69 separate saving", saving.bill, "+ L times", saving.unfilled)


if __name__ == "__main__":
    main()
