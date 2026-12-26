"""Generate six disjoint replication blocks using only the earlier numerical task specifications."""
from argparse import ArgumentParser
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path

from .price44_design import blocks, ledger, optimize
from .price_reversal import BASE, amount_matches, check, columns, excluded, key, partner, total
from .rollup43_design import display
from .runner import save


EXCHANGE = Path(__file__).resolve().parents[1]/(
    "research/benchmark-results/identification-controls/price-exchange/control.json")
EXCHANGE_SHA = "8c6c0200d6803e47ac18fa92a2a7c44a411a54b73e4e79810594afd252df89a4"


def prior_amounts():
    alt = EXCHANGE.read_bytes()
    if sha256(alt).hexdigest() != EXCHANGE_SHA:
        raise ValueError("Exchange bank changed")
    return excluded() | {tuple(sorted(t["amounts"])) for b in (*blocks(), *json.loads(alt)["blocks"])
                         for t in (b, *b["old"])}


def generate():
    reserved = prior_amounts()
    used = set()
    triples = [v for v in combinations(range(1, 21), 3) if sum(v) == 20]
    quads = [v for v in combinations(range(1, 21), 4) if sum(v) == 33]
    pool = sorted((a+b for a in triples for b in quads if len(set(a+b)) == 7
                   and tuple(sorted(a+b)) not in reserved), key=key)
    volumes = columns()

    def candidates(n):
        for v in pool:
            if tuple(sorted(v)) in reserved or v[:3] in used:
                continue
            matches = amount_matches(v)
            if len(matches) == n:
                yield v, matches

    def take(v):
        reserved.add(tuple(sorted(v)))
        used.add(v[:3])

    old = []
    for v, masks in candidates(2):
        other, = set(masks)-{BASE}
        col = next((c for c in volumes if abs(total(c, other)-14) > 4), None)
        if col:
            take(v)
            old.append(dict(amounts=v, volumes=col))
            if len(old) == 12:
                break
    cohort = []
    for v, masks in candidates(5):
        paired = partner(masks, volumes)
        if paired is not None:
            take(v)
            start = 2*len(cohort)
            cohort.append(dict(number=len(cohort)+1, amounts=v, **paired, old=old[start:start+2]))
            if len(cohort) == 6:
                break
    if len(old) != 12 or len(cohort) != 6:
        raise ValueError("No complete disjoint replication pool")
    return cohort


def validate(cohort):
    forbidden = prior_amounts()
    if any(tuple(sorted(job["amounts"])) in forbidden for b in cohort for job in (b, *b["old"])):
        raise ValueError("Amount multiset previously reserved")
    grid = check(cohort)
    for cell in grid:
        b = cohort[cell["block"]-1]
        group = dict(owner=b["number"], mirrored=cell["mirrored"], names="FDGBAEC", view="EGCFDBA")
        item = dict(ledger=cell["ledger"], width=cell["width"], changed=cell["reversed_price"])
        win = cell["optimal"]
        expected = cell["costs"][win], display(win, group["names"])
        if optimize(ledger(b, group, item=item)) != expected:
            raise ValueError("Dynamic program disagrees with exhaustive search")
        if cell["ledger"] == "flat" and cell["width"] == 1 and not cell["reversed_price"]:
            for j in range(2):
                if optimize(ledger(b, group, old=j)) != expected:
                    raise ValueError("Learning optimum changed")
    return dict(scope="fresh_numerical_replication_only", model_calls=0, blocks=cohort, checks=grid)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    save(parser.parse_args().output, validate(generate()))
