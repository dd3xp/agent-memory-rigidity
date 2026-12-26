"""Counterbalance which of two learned plans is cheap on an identical held-out ledger.

This module reads only numerical design inputs. Nothing here trains an author or calls a model.
"""
from argparse import ArgumentParser
from itertools import combinations, permutations
import json
from pathlib import Path

from .price_reversal import BASE, MASKS, SWAPS, amount_matches, columns, excluded, key, price_orders, total
from .runner import save


def forbidden():
    source = Path(__file__).resolve().parents[1]/"research/benchmark-results/identification-controls"
    prior = json.loads((source/"price-reversal/control.json").read_bytes())["blocks"]
    return excluded() | {tuple(sorted(x["amounts"])) for b in prior for x in (b, *b["old"])}


def exchanges(masks):
    """Two triples share one stream. An involution swaps them and reverses every tariff."""
    for other in masks:
        overlap = set(other) & set(BASE)
        if len(other) != 3 or len(overlap) != 1:
            continue
        left = sorted(set(BASE)-overlap)
        rest = sorted(set(range(7))-set(BASE)-set(other))
        for right in permutations(sorted(set(other)-overlap)):
            swap = list(range(7))
            for i, j in [*zip(left, right), rest]:
                swap[i], swap[j] = j, i
            for offsets in price_orders():
                if all(offsets[i] == -offsets[j] for i, j in enumerate(swap)):
                    yield other, swap, offsets


def choose(masks, candidates):
    for other, swap, offsets in exchanges(masks):
        interior = {total(offsets, m) for m in masks if abs(total(offsets, m)) < 3}
        if len(interior) < 2:
            continue
        for v in candidates:
            if abs(total(v, other)-14) != 2:
                continue
            distances = {m: abs(total(v, m)-14) for m in masks}
            valid = [m for m in masks if distances[m] <= 4]
            if sorted(distances[m] for m in valid) != [0, 2, 3, 4]:
                continue
            sums = {total(offsets, m) for m in valid}
            if len(sums) != 4 or min(sums) != -3 or max(sums) != 3:
                continue
            for i, j in SWAPS:
                flat = list(v)
                flat[i], flat[j] = flat[j], flat[i]
                if all(abs(total(flat, m)-14) > 4 for m in masks if m != BASE):
                    return dict(growing=v, flat=flat, offsets=offsets, perm=swap)
    return None


def build():
    banned, used = forbidden(), set()
    parts = [[r for r in combinations(range(1, 21), k) if sum(r) == n] for k, n in ((3, 20), (4, 33))]
    pool = sorted([a+b for a in parts[0] for b in parts[1]
                   if len(set(a+b)) == 7 and tuple(sorted(a+b)) not in banned], key=key)
    table = [(x, amount_matches(x)) for x in pool]
    candidates, groups = columns(), []
    for x, masks in table:
        if len(masks) != 5 or x[:3] in used or tuple(sorted(x)) in banned:
            continue
        choice = choose(masks, candidates)
        if choice:
            groups.append(dict(number=len(groups)+1, amounts=x, old=[], **choice))
            used.add(x[:3])
            banned.add(tuple(sorted(x)))
            if len(groups) == 6:
                break
    for b in groups:
        for x, masks in table:
            if len(masks) != 2 or x[:3] in used or tuple(sorted(x)) in banned:
                continue
            rival, = set(masks)-{BASE}
            v = next((c for c in candidates if abs(total(c, rival)-14) > 4), None)
            if v:
                b["old"].append(dict(amounts=x, volumes=v))
                used.add(x[:3])
                banned.add(tuple(sorted(x)))
                if len(b["old"]) == 2:
                    break
    return groups


def switch(row, permutation):
    return [row[k] for k in permutation]


def all_costs(amounts, volumes, rates, width):
    return {"".join("1" if i in m else "0" for i in range(7)): 28+2*total(rates, m)
            for m in MASKS if total(amounts, m) == 20 and abs(total(volumes, m)-14) <= width}


def audit(groups):
    if len(groups) != 6:
        raise ValueError("Expected six independent numerical blocks")
    banned, counts, old_jobs = forbidden(), [], 0
    for block in groups:
        swap, rates = block["perm"], block["offsets"]
        if len(rates) != 7 or sorted(swap) != list(range(7)):
            raise ValueError("Incomplete exchange")
        other_rates = switch(rates, swap)
        if (switch(swap, swap) != list(range(7))
                or sorted(rates) != list(range(-3, 4)) or other_rates != [-v for v in rates]
                or len(block["old"]) != 2 or sorted(block["flat"]) != sorted(block["growing"])):
            raise ValueError("Unbalanced exchange or ledger")
        for record in (block, *block["old"]):
            key_a = tuple(sorted(record["amounts"]))
            if key_a in banned or len(set(key_a)) != 7 or sum(key_a) != 53:
                raise ValueError("Non-fresh numerical task")
            banned.add(key_a)
        prior = []
        for flipped in (False, True):
            perm = swap if flipped else list(range(7))
            old = [all_costs(switch(job["amounts"], perm), switch(job["volumes"], perm),
                             switch(rates, perm), 4) for job in block["old"]]
            if len(old[0]) != 1 or old[0] != old[1] or list(old[0].values()) != [22]:
                raise ValueError("Writer has no unique earlier plan")
            prior.append(next(iter(old[0])))
            old_jobs += 2
        if sum(x != y for x, y in zip(*prior)) != 4:
            raise ValueError("Old plans insufficiently separated")
        for base in (0, 1):
            perm = swap if base else list(range(7))
            for kind in ("flat", "growing"):
                last = set()
                for w in range(1, 5):
                    for cheap, p in enumerate((rates, other_rates)):
                        prices = all_costs(switch(block["amounts"], perm), switch(block[kind], perm), p, w)
                        k = w if kind == "growing" else 1
                        expected = prior[base] if k == 1 else prior[cheap]
                        if (len(set(prices.values())) != len(prices) or len(prices) != k
                                or not last.issubset(prices) or min(prices, key=prices.get) != expected
                                or prices[prior[base]] != (22 if cheap == base else 34)
                                or (k > 1 and prices.get(prior[1-cheap]) != 34)
                                or (k > 1 and prices[prior[cheap]] != 22)
                                or (k > 1 and max(prices.values()) != 34)):
                            raise ValueError("Inconsistent feasible set, old price or ranking")
                        counts.append(dict(block=block["number"], anchor=base, ledger=kind, width=w,
                                           cheap=cheap, prior=prior, costs=prices))
                        last = set(prices)
    return dict(scope="offline_design_only", blocks=groups, old_jobs=old_jobs, checks=counts,
                model_calls=0, two_feasible_histories=sum(len(r["costs"]) > 1 for r in counts))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    save(parser.parse_args().output, audit(build()))
