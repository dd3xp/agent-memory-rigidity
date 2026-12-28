"""A design-only control: vary cues in practice while holding the current order fixed."""

from collections import Counter, defaultdict
from functools import lru_cache
from itertools import permutations, product

from . import openness47_design as design
from .awm64_design import replica
from .rollup43_request import ORDERS
from .rollup_geometry import PLANS
from .rollup_relabel import PANELS, signature


ROLES = tuple(range(7))
TARGETS = (design.A, design.B)


def _check(condition):
    if not condition:
        raise ValueError("Practice counterbalance failed")


def cycles(mapping):
    """Permutation maps each current role to its old role under one cue."""
    _check(tuple(sorted(mapping)) == ROLES)
    visited, sizes = set(), []
    for start in ROLES:
        if start in visited:
            continue
        current, length = start, 0
        while current not in visited:
            visited.add(current)
            current = mapping[current]
            length += 1
        sizes.append(length)
    return tuple(sorted(sizes))


def matching_key(mapping):
    # There are five identical amounts and a separate pair on each current order.
    # Match these groups in both directions, not the distinct practice amounts.
    forward = tuple(role < 5 for role in mapping)
    reverse = tuple(mapping.index(i) < 5 for i in ROLES)
    return cycles(mapping), forward, reverse


@lru_cache(maxsize=1)
def layouts():
    """Return every qualifying (letter maps, row maps) pair, without any model data."""
    buckets = defaultdict(lambda: [[], []])
    for mapping in permutations(ROLES):
        if any(i == j for i, j in enumerate(mapping)):
            continue
        target = "".join(design.A[i] for i in mapping)
        if target in TARGETS:
            buckets[matching_key(mapping)][TARGETS.index(target)].append(mapping)
    pairs = [pair for a, b in buckets.values() for pair in product(a, b)]
    # Same number of positions with a different visible stream letter in each cell.
    return tuple((letters, rows) for letters, rows in product(pairs, repeat=2)
                 if all(sum(i != j for i, j in zip(p, q, strict=True)) == 6
                        for p, q in product(letters, rows)))


def practice(group, layout, by_name, by_row):
    """Create two old jobs only. Use the original group for every new order."""
    _check(layout in layouts() and (by_name, by_row) in PANELS)
    letters, rows = layout[0][by_name], layout[1][by_row]
    names = group["names"]
    old_names = "".join(names[letters.index(i)] for i in ROLES)
    old_view = "".join(old_names[rows[names.index(letter)]] for letter in group["view"])
    prior = dict(group, names=old_names, view=old_view)
    return tuple(design.task(prior, old=i) for i in range(2))


def copies(old, current):
    """Read the sole valid practice action by its displayed letter and screen row."""
    actions = design.feasible(old)
    _check(len(actions) == 1)
    action, = actions
    keyed = dict(zip(design.NAMES, action, strict=True))
    positions = {new["stream"]: keyed[prior["stream"]]
                 for prior, new in zip(old["streams"], current["streams"], strict=True)}
    return action, "".join(positions[k] for k in design.NAMES)


def anchor_from_prices(current):
    """Counterexample with no old job, previous action, writer, row index or task id."""
    groups = defaultdict(list)
    for row in current["streams"]:
        delta = row["prices"][ORDERS[1]] - row["prices"][ORDERS[0]]
        groups[row["amount"]].append((delta, row["stream"]))
    _check(sorted(map(len, groups.values())) == [2, 5])
    extreme = max((d for values in groups.values() for d, _ in values), key=abs)
    picked = set()
    for values in groups.values():
        ranked = sorted(values, key=lambda item: extreme * item[0])
        count = 2 if len(values) == 5 else 1
        picked.update(letter for _, letter in ranked[:count])
    return "".join("1" if name in picked else "0" for name in design.NAMES)


def presence_only(current, has_extra_field):
    """The input is one bit about the presentation, never the added text."""
    if has_extra_field:
        return anchor_from_prices(current)
    costs = design.feasible(current)
    return min(costs, key=costs.get)


def _check_presence(held, menus, endpoints):
    contrast = Counter()
    for key, current in held.items():
        width, changed = key
        absent = presence_only(current, False)
        present = presence_only(current, True)
        costs = menus[key]
        _check(absent in costs and present in costs and present == endpoints[0])
        contrast["joint_delivery"] += 1
        if width == 1 or not changed:
            _check(absent == present and costs[absent] == min(costs.values()))
            contrast["forced_or_stable_identical"] += 1
            continue
        _check(absent == endpoints[1] and costs[present] - costs[absent] == 12)
        contrast["repriced_multi_to_old"] += 1
        contrast["bill_gap"] += costs[present] - costs[absent]
    return contrast


def _outcomes(job, role_names):
    rows = {r["stream"]: r for r in job["streams"]}
    ordered = [rows[name] for name in role_names]
    for bits in PLANS:
        selected = [r for r, b in zip(ordered, bits, strict=True) if b == "1"]
        bill = sum(r["prices"][ORDERS[int(b)]] for r, b in zip(ordered, bits, strict=True))
        amount = sum(r["amount"] for r in selected)
        volume = sum(r["volume"] for r in selected)
        yield amount, volume, bill, amount == job["target"] and abs(volume-job["center"]) <= job["tolerance"]


def qualify():
    """Exhaust the public task geometry. Totals count constructed checks, not independent samples."""
    schedule = replica()["schedule"]
    totals, policies, presence = Counter(), defaultdict(Counter), Counter()
    for group in schedule:
        names = group["names"]
        endpoints = tuple(design.display(bits, names) for bits in TARGETS)
        prior = [list(_outcomes(design.task(group, old=i), names)) for i in range(2)]
        held = {(width, changed): design.task(group, item=dict(width=width, changed=changed))
                for width, changed in product(design.WIDTHS, (False, True))}
        menus = {k: design.feasible(job) for k, job in held.items()}
        for key, job in held.items():
            _check(anchor_from_prices(job) == endpoints[0])
            totals["blind_anchor_matches"] += 1
            _check(len(menus[key]) == key[0])
        presence.update(_check_presence(held, menus, endpoints))
        for layout in layouts():
            predictions = defaultdict(dict)
            for n, p in PANELS:
                first, second = practice(group, layout, n, p)
                letters = layout[0][n]
                old_names = "".join(names[letters.index(i)] for i in ROLES)
                for i, old in enumerate((first, second)):
                    _check(prior[i] == list(_outcomes(old, old_names)))
                    _check(design.feasible(old) == {design.display(design.A, old_names): 22})
                    _check(sum(a["stream"] != b for a, b in zip(old["streams"], group["view"], strict=True)) == 6)
                    totals["practice_tables"] += 1
                sample = held[2, False]
                letter, row = copies(first, sample)
                _check((letter, row) == copies(second, sample) == (endpoints[n], endpoints[p]))
                for k, job in held.items():
                    width, changed = k
                    _check([r["stream"] for r in job["streams"]] == list(group["view"]))
                    for label, answer in (("letters", letter), ("rows", row),
                                          ("blind_anchor", anchor_from_prices(job))):
                        predictions[label, k][n, p] = 1 if answer == endpoints[0] else -1
                        costs = menus[k]
                        counts = policies[label]
                        if width == 1:
                            counts["forced"] += 1
                            counts["forced_miss"] += int(answer not in costs)
                            continue
                        _check(answer in costs and costs[answer] in (22, 34))
                        counts["multi"] += 1
                        counts["bill"] += costs[answer]
                        counts["overpaid"] += int(costs[answer] != min(costs.values()))
                        counts["changed_overpaid" if changed else "stable_overpaid"] += int(costs[answer] == 34)
            for (label, _), values in predictions.items():
                target = {"letters": "name", "rows": "position", "blind_anchor": "invariant"}[label]
                _check(all(value == 4 * int(axis == target) for axis, value in signature(values).items()))
                totals["signature_checks"] += 1
    return dict(sheets=len(schedule), layouts=len(layouts()), controls=dict(totals),
                presence_only=dict(presence), old_plan_checks=totals["practice_tables"] * len(PLANS),
                policies={k: dict(v) for k, v in policies.items()}, model_calls=0)


if __name__ == "__main__":
    import json
    print(json.dumps(qualify(), indent=2, sort_keys=True))
