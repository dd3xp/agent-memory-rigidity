"""Offline matched ledgers. No model access, task dispatch, or experiment records."""

from itertools import combinations, product
import json
from pathlib import Path

from .equivalent_quotes import twins, verify
from .price45_design import blocks
from .price46_design import ORDERS, feasible
from .price_replication import prior_amounts
from .price_reversal import BASE, MASKS, key, total

ROOT = Path(__file__).resolve().parents[1] / "research" / "benchmark-results"
CERTIFICATE = ROOT / "identification-controls" / "menu-switches" / "control.json"
ORDINARY = "1110000"
# Submitted seven-bit plan -> current full charge, initially enabled.
OPTION = {22: "0010110", 26: "0001101", 30: "0101110"}
SWAPS = {22: (0, 2), 26: (4, 5), 30: (3, 6)}
VOLUME = (1, 6, 7, 1, 1, 6, 12)
OFFSET = (-3, -1, 1, -2, 0, 2, 3)
FACES = tuple(part for k in range(4) for part in combinations(OPTION, k))
SHAMS = ((22,), (22, 26))
MENUS = tuple((a, False) for a in FACES) + tuple((a, True) for a in SHAMS)


def _bits(indices):
    return "".join("1" if i in indices else "0" for i in range(7))


def _fingerprint(row):
    return tuple(sorted(row))


def _excluded():
    return prior_amounts() | {_fingerprint(task["amounts"])
                              for b in blocks() for task in (b, *b["old"])}


def _matches(row):
    return tuple(m for m in MASKS if total(row, m) == 26)


def held_out(excluded):
    """Solve A+B+C = C+E+F = D+E+G = B+D+E+F = 26 and total = 53."""
    rows = []
    for e, b in product(range(1, 21), repeat=2):
        row = (e + 1 - b, b, 25 - e, 25 - e - b, e, 1, 1 + b)
        if min(row) < 1 or max(row) > 20 or len(set(row)) != 7:
            continue
        if _fingerprint(row) in excluded:
            continue
        if {_bits(mask) for mask in _matches(row)} == {ORDINARY, *OPTION.values()}:
            rows.append(row)
    bank = {}
    for row in sorted(rows, key=key):
        bank.setdefault(_fingerprint(row[:3]), row)
    return list(bank.values())


def _parts(target, length):
    if length == 1:
        yield (target,)
        return
    for value in range(1, target - length + 2):
        for tail in _parts(target - value, length - 1):
            yield (value,) + tail


def training(excluded):
    triples = [a for a in combinations(range(1, 21), 3) if sum(a) == 26]
    rest = [a for a in combinations(range(1, 21), 4) if sum(a) == 27]
    amounts = sorted((a + b for a, b in product(triples, rest) if len(set(a + b)) == 7), key=key)
    used = set(excluded)
    volumes = sorted((a + b for a, b in product(_parts(14, 3), _parts(20, 4))
                      if max(a + b) <= 12), key=key)
    used_volumes = {_fingerprint(VOLUME)}
    for row in amounts:
        if _fingerprint(row) in used:
            continue
        matches = _matches(row)
        if len(matches) != 2:
            continue
        rival, = set(matches) - {BASE}
        volume = next(v for v in volumes if abs(total(v, rival) - 14) > 4
                      and _fingerprint(v) not in used_volumes)
        used.add(_fingerprint(row))
        used_volumes.add(_fingerprint(volume))
        yield dict(amounts=list(row), volumes=list(volume))


def generate():
    excluded = _excluded()
    new = held_out(excluded)
    old = training(excluded | {_fingerprint(row) for row in new})
    return [dict(amounts=list(row), old=[next(old), next(old)]) for row in new]


def volumes(enabled, sham=False):
    """Disable an alternative by swapping its own two volume entries."""
    if tuple(sorted(enabled)) != tuple(enabled) or tuple(enabled) not in FACES:
        raise ValueError("Unrecognized set of plans")
    if sham and tuple(enabled) not in SHAMS:
        raise ValueError("The sham is matched only for menus 22 and 22+26")
    row = list(VOLUME)
    for price, (i, j) in SWAPS.items():
        if price not in enabled:
            row[i], row[j] = row[j], row[i]
    if sham:
        row[0], row[1] = row[1], row[0]
    return tuple(row)


def ledger(amounts, volume, tolerance, mirror=False, old_cheap=False):
    """Use complementary targets for a mirrored row-by-row problem."""
    sign = -1 if mirror != old_cheap else 1
    streams = []
    for name, amount, size, offset in zip("ABCDEFG", amounts, volume, OFFSET, strict=True):
        prices = {ORDERS[0]: 4 + sign * offset, ORDERS[1]: 4 - sign * offset}
        streams.append(dict(stream=name, amount=amount, volume=size, prices=prices))
    return dict(streams=streams, target=27 if mirror else 26,
                center=20 if mirror else 14, tolerance=tolerance)


def _check_board(spec, expected, mirror):
    if mirror:
        expected = {k.translate(str.maketrans("01", "10")): v for k, v in expected.items()}
    if feasible(spec) != expected:
        raise ValueError("Changed feasible plans or fees")
    for bits in expected:
        achieved = sum(row["volume"] for row, x in zip(spec["streams"], bits, strict=True) if x == "1")
        if achieved != spec["center"]:
            raise ValueError("Unequal volume margins among accepted plans")
    # Both tariff renderings must preserve charges even for rejected complete plans.
    verify(spec, *twins(spec))


def _check_rows(blocks):
    if len(blocks) != 12:
        raise ValueError("Unexpected bank size")
    excluded = _excluded()
    for b in blocks:
        if len(b["old"]) != 2:
            raise ValueError("Need two training problems")
        for item in (b, *b["old"]):
            row = item["amounts"]
            if (len(row) != 7 or len(set(row)) != 7 or min(row) < 1 or max(row) > 20
                    or sum(row) != 53 or _fingerprint(row) in excluded):
                raise ValueError("Reused or invalid amount set")
            excluded.add(_fingerprint(row))
            vol = item.get("volumes", VOLUME)
            if len(vol) != 7 or sum(vol) != 34 or min(vol) < 1 or max(vol) > 12:
                raise ValueError("Invalid volume set")


def audit(bank):
    _check_rows(bank)
    current = old = 0
    for b in bank:
        for mirror in (False, True):
            for item, cheap in product(b["old"], (False, True)):
                spec = ledger(item["amounts"], item["volumes"], 4, mirror, cheap)
                _check_board(spec, {ORDINARY: 22 if cheap else 34}, mirror)
                old += 1
            for k in (1, 2, 3, 4):
                for active, sham in MENUS:
                    spec = ledger(b["amounts"], volumes(active, sham), k, mirror)
                    fees = {ORDINARY: 34, **{OPTION[v]: v for v in active}}
                    _check_board(spec, fees, mirror)
                    current += 1
    return dict(training_boards=old, held_out_boards=current,
                equivalent_rendering_pairs=current + old,
                plan_checks_per_rendering=128, observations=0)


def certificate():
    bank = generate()
    return dict(blocks=bank, checked=audit(bank), optional_plans={str(k): v for k, v in OPTION.items()},
                tariff_offsets=list(OFFSET), full_menu_volumes=list(VOLUME))


if __name__ == "__main__":
    if json.dumps(certificate(), sort_keys=True) != json.dumps(
            json.loads(CERTIFICATE.read_bytes()), sort_keys=True):
        raise SystemExit("Menu-switch certificate does not match")
    print("Verified fresh numerical inputs, independent switches and paired tariffs")
