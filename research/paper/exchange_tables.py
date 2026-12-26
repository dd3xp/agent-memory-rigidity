"""Produce review tables using just the eight anonymous v46 cells and their margins."""
import csv
from fractions import Fraction
from io import StringIO
import json
from pathlib import Path

from .exchange_counts import MANY, ONE, PAIRS, reconstruct, require


ROOT = Path(__file__).resolve().parents[1]/"benchmark-results"/"release-v46-history-exchange"


def _table(columns, rows):
    out = StringIO(newline="")
    sheet = csv.writer(out, lineterminator="\n")
    sheet.writerow(columns.split())
    sheet.writerows(rows)
    return out.getvalue().encode()


def _contexts(groups, result):
    yield "multiple", "both", result["primary"]
    yield "single", "both", result["single"]
    for regime in ("stable", "changed"):
        yield "multiple", regime, result[regime]
    for width, row in sorted(result["widths"].items()):
        yield width, "both", row
    for cell in sorted(groups["cells"], key=lambda c: (c["width"], c["changed"])):
        yield str(cell["width"]), "changed" if cell["changed"] else "stable", cell


def _actions(contexts):
    for width, regime, row in contexts:
        n = row["scenes"] if "scenes" in row else row["count"]
        single = width in ("single", "1")
        for pos, role in enumerate(ONE if single else MANY):
            arm = row["arms"][role]
            submitted = arm["submitted"]
            success = arm["delivered"]
            costly = 0 if single else arm["target"]
            optimal = arm["optimal"]
            other = success-optimal-costly
            middle_fee = arm["accepted_regret"]-12*costly
            require(other >= 0 and 2*other <= middle_fee <= 10*other)
            common = row["all_delivered"]
            size, prices = ((common["count"], common["charged"]) if isinstance(common, dict)
                            else (common, row["all_delivered_prices"]))
            yield (width, regime, role, n, submitted, 7*submitted, success, submitted-success,
                   n-submitted, optimal, costly, other, arm["target"] if single else 0,
                   arm["neither"], arm["charged"], arm["accepted_regret"], 12*costly,
                   middle_fee, size, prices[pos])


def _comparisons(contexts):
    for width, regime, row in contexts:
        one = width in ("single", "1")
        roles = ONE if one else MANY
        n = row["scenes"] if "scenes" in row else row["count"]
        for pair, left, right in PAIRS:
            a, b = roles[left], roles[right]
            x, y = (row["arms"][arm]["target"] for arm in (a, b))
            z = row["comparisons"][pair]
            both = z["both"]
            lost, saved = z["lost"], z["rescued"]
            yield (width, regime, a, b, "infeasible_B" if one else "cost_34", n, x, y, x-y,
                   both, lost, saved, n-both-lost-saved, z["price_delta"] if both else "")


def _persistence(groups):
    # Two distinct old targets use the same off observation. Never sum their denominators.
    for fee in ("22", "34"):
        for arm in ("history", "off"):
            for width, group in sorted(groups["crossover"].items()):
                row = group[fee][arm]
                yield (width, fee, arm, groups["admitted"], row["persist"], row["stable_only"],
                       row["changed_only"], row["neither"])


def _signed_tail(sign_counts):
    # Enumerate the polynomial over possible signed sums as a second check, without factorials.
    pos, neg, _ = sign_counts
    weights = {0: 1}
    for _ in range(pos+neg):
        weights = {d: weights.get(d-1, 0)+weights.get(d+1, 0)
                   for d in range(min(weights)-1, max(weights)+2, 2)}
    return Fraction(sum(n for d, n in weights.items() if abs(d) >= abs(pos-neg)), sum(weights.values()))


def build(groups):
    result = reconstruct(groups)
    if not result["admitted"]:
        raise ValueError("No complete data to tabulate")
    contexts = list(_contexts(groups, result))
    focus = result["primary"]
    p = _signed_tail(focus["sign_counts"])
    require(str(p) == result["test"]["two_sided"])
    rows = []
    for width, regime, item in contexts:
        one = width in ("single", "1")
        counts = [item["arms"][a]["target"] for a in (ONE if one else MANY)]
        plus, minus, ties = item["sign_counts"]
        rows.append(dict(width=width, regime=regime, outcome="infeasible_B" if one else "cost_34",
                         positive=plus, negative=minus, ties=ties, paired=plus+minus+ties, net=plus-minus,
                         first_minus_off=counts[0]-counts[2], off_minus_second=counts[2]-counts[1]))
    meta = dict(test=result["test"], paired_writers=groups["admitted"], contrasts=rows,
                primary=dict(width="multiple", regime="both", net=focus["net"], scenes=focus["scenes"]),
                omit_one_and_signs=groups["block_summary"])
    return {
        "actions.csv": _table("width prices arm n submitted paid_operations delivered rejected no_submission "
                              "optimal costly_anchor intermediate infeasible_B neither_anchor charged "
                              "accepted_regret anchor_regret intermediate_regret triple_n triple_charge",
                              _actions(contexts)),
        "comparisons.csv": _table("width prices left right target n left_hits right_hits net both left_losses "
                                  "left_rescues both_failed price_delta_on_joint", _comparisons(contexts)),
        "persistence.csv": _table("width original_fee group n both stable_only changed_only neither",
                                  _persistence(groups)),
        "contrast.json": (json.dumps(meta, sort_keys=True, indent=2)+"\n").encode(),
    }


def check():
    groups = json.loads((ROOT/"counts.json").read_bytes())
    for name, payload in build(groups).items():
        if (ROOT/name).read_bytes().replace(b"\r\n", b"\n") != payload:
            raise ValueError("Projection differs for "+name)
    print("Verified four history-exchange tables using public counts only.")


if __name__ == "__main__":
    check()
