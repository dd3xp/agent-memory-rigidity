"""Supplementary v64 block diagnostics. No requests, text exports or score changes."""

from collections import Counter
from fractions import Fraction
from itertools import permutations

from .awm64_design import ARMS, MENUS
from .awm64_score import fee_score, indexed, screen, service_score
from .practice_fees import Tariff
from .schedule_offers import require


LOW = ("low0", "low1", "low2")


def _pair(facts, note):
    """Each tuple stays paired when its position receives a different price."""
    f, n = int(facts["service"] == "bundle"), int(note["service"] == "bundle")
    bill = note["bill"] - facts["bill"]
    return n - f, n, bill, facts["optimal"] and note["optimal"]


def _block(triple):
    (a, x, bill, _), (b, y, _, left), (c, z, _, right) = triple
    located = int(a == 1 and bill > 0 and left and right)
    return (a, b, c, x, y, z, bill, located)


def _add(a, b):
    return tuple(x + y for x, y in zip(a, b, strict=True))


def _passes(state, trained):
    cells = {key: dict(net=state[i], note_bundle=state[3+i], bill=state[6] if not i else None)
             for i, key in enumerate(LOW)}
    return screen(cells, True, trained, state[7])


def _distribution(blocks):
    """Count label assignments with multiplicity, including identical outcomes."""
    states = Counter({(0,) * 8: 1})
    for block in blocks:
        options = Counter(_block(perm) for perm in permutations(block))
        updated = Counter()
        for previous, count in states.items():
            for delta, weight in options.items():
                updated[_add(previous, delta)] += count * weight
        states = updated
    require(sum(states.values()) == 6 ** len(blocks))
    return states


def _contrasts(total):
    a, b, c = total[:3]
    return {"D0-D1": a-b, "D0-D2": a-c, "D1-D2": b-c,
            "twice_zero_vs_paid": 2*a-b-c, "second_difference": a-2*b+c}


def reference(blocks, trained):
    """Descriptive reference conditional on complete delivery and sharp label invariance."""
    require(len(blocks) >= 2 and 0 <= trained <= len(blocks))
    actual = [_block(b) for b in blocks]
    total = tuple(map(sum, zip(*actual, strict=True)))
    observed = _contrasts(total)
    leave_one = [_contrasts(tuple(x-y for x, y in zip(total, v, strict=True))) for v in actual]
    ranges = {k: [min(row[k] for row in leave_one), max(row[k] for row in leave_one)]
              for k in observed}
    states = _distribution(blocks)
    result = dict(assignments=sum(states.values()), observed=observed,
                  omit_one_ranges=ranges, localized=total[7], screen=_passes(total, trained),
                  screen_assignments=sum(n for v, n in states.items() if _passes(v, trained)))
    tails = {}
    for k in ("twice_zero_vs_paid", "second_difference"):
        counts = Counter()
        for state, count in states.items():
            counts[_contrasts(state)[k]] += count
        tails[k] = dict(at_least=sum(n for val, n in counts.items() if val >= observed[k]),
                        tied=counts[observed[k]], support=len(counts))
    return dict(result, reference_counts=tails)


def sensitivity(groups, report):
    """Return aggregate counts only. Never select a subset of delivered cases."""
    official = fee_score(groups, report)
    if not official["all_delivered"]:
        return {"available": False, "reason": "incomplete delivery"}
    blocks = []
    for _, _, raw in indexed(groups, report):
        blocks.append(tuple(_pair(*(service_score(m, raw[m][arm]) for arm in ARMS[:2]))
                            for m in LOW))
    for m, cell in official["cells"].items():
        require(cell["service_loss"] == (4 if m in LOW else -4) * cell["net"])
        require(cell["bill"] == cell["service_loss"] + cell["dispatch_loss"])
    out = reference(blocks, official["twice_bundle"])
    require(out["screen"] == official["descriptive_screen"])
    require(out["localized"] == official["localized"])
    require(all(out["observed"][k] == v for k, v in official["contrasts"].items()))
    return dict(out, available=True)


def _policy(tariff, penalty):
    choices = tariff.branches()
    perceived = {name: row["floor"] + penalty(getattr(tariff, name))
                 for name, row in choices.items()}
    require(len(set(perceived.values())) == 2)
    service = min(perceived, key=perceived.get)
    chosen = choices[service]
    return dict(service=service, routes=chosen["routes"], bill=chosen["floor"],
                optimal=chosen["floor"] == min(row["floor"] for row in choices.values()))


def counterexample():
    """Two distinct decision rules coincide at every registered price and route."""
    def baseline(p):
        return 0

    def step(p):
        return 6 * int(p > 0)

    def smooth(p):
        return 8 * Fraction(p) / (1 + p)

    for second in (46, 42):
        training = Tariff(second, 7, 3)
        require(_policy(training, baseline) == _policy(training, step) == _policy(training, smooth))
        require(_policy(training, baseline)["service"] == "bundle")
    pairs = {}
    for menu, fees in MENUS.items():
        tariff = Tariff(22, *fees)
        a, b = _policy(tariff, step), _policy(tariff, smooth)
        require(a == b)
        pairs[menu] = _pair(_policy(tariff, baseline), a)
    k = Fraction(1, 8)
    between = Tariff(22, 2+k, k)
    require(_policy(between, step)["service"] != _policy(between, smooth)["service"])
    blocks = [tuple(pairs[m] for m in LOW)] * 8
    return dict(synthetic=True, practice_settings_equal=2, registered_menus_equal=len(pairs),
                distinct_at_one_eighth=True, illustrative_label_reference=reference(blocks, 8))
