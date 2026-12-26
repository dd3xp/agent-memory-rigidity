"""Check frozen releases before unpacking. Read counts only. No execution of ZIP content."""

import argparse
import csv
import hashlib
import io
import json
import zipfile
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

# Separate from the packages' internal checks. Each role has one frozen artifact.
PINS = {
    "basic": (130082, "622f678c76edd4780eac36e38f78da899e63fa6a6e7a465b642f38c9926a8f06"),
    "tariff": (179220, "ddcbc2fc67947e2d53748a45815e9923cae2f3467122a4d35ef874226801d98a"),
    "ledger": (28487, "e6bb26ea602735028d39b875a303323917495ad51bf26321d100d580758080a3"),
    "side": (25723, "e899d637b2385304a6d9629ad3f28065733ada18e330f2f6559928ac5549e901"),
    "feedback": (23944, "1148025647ed5fc3f1b0c636818cd4847732fec9ade18a536742f5131c703f89"),
}
SERIES = {"read_cost": 2, "competing": 28, "repair": 40, "bound": 41, "third": 42,
          "tolerance": 43, "prices": 44, "interrupted": 45, "exchange": 46}
CORE = "research/benchmark-results/identification-controls/evidence-units/block-counts.json"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def pinned(role, path):
    size, digest = PINS[role]
    path = Path(path)
    require(path.is_file() and not path.is_symlink(), "Expected a regular file for " + role)
    with path.open("rb") as f:
        data = f.read(size + 1)
    require(len(data) == size and hashlib.sha256(data).hexdigest() == digest,
            "Unexpected size or SHA-256 for " + role)
    return data


@dataclass(frozen=True)
class Result:
    version: int
    status: str
    units: int
    positions: int
    net: int
    estimate: Fraction
    tail: str


def two_sided(deltas):
    """Exact symmetric sign tail. Keep the source's unit of assignment."""
    mass = Counter({0: 1})
    for delta in deltas:
        if not delta:
            continue
        changed = Counter()
        for total, ways in mass.items():
            changed[total - delta] += ways
            changed[total + delta] += ways
        mass = changed
    threshold = abs(sum(deltas))
    return str(Fraction(sum(w for v, w in mass.items() if abs(v) >= threshold), sum(mass.values())))


def contrasts(version, status, positions, deltas):
    require(0 < len(deltas) <= positions, "Invalid comparison units")
    net = sum(deltas)
    p = "" if status in ("descriptive", "stopped") else two_sided(deltas)
    return Result(version, status, len(deltas), positions, net, Fraction(net, positions), p)


def core(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        studies = json.loads(z.read(CORE))["studies"]
    require(len(studies) == len(SERIES) and {r["study"] for r in studies} == set(SERIES),
            "Missing core comparison")
    for r in studies:
        counts = r["delta_counts"]
        require(len(counts) == 5 and all(type(n) is int and n >= 0 for n in counts), "Bad counts")
        deltas = [d for d, n in enumerate(counts, -2) for _ in range(n)]
        row = contrasts(SERIES[r["study"]], r["analysis"], r["opportunities"], deltas)
        require((row.net, row.tail) == (r["first"] - r["second"], r["tail"]), "Core mismatch")
        yield row


def sparse(r):
    """v34/36 only. One unidirectional error per discordant pair, zero elsewhere."""
    v = int(r["study"])
    n, paired, diff, kept, correct, own, rival, double, absent = (
        int(r[k]) for k in ("scenes", "joint", "different", "blank_ok_diff", "correct",
                            "own", "rival", "double", "absent"))
    require(v in (34, 36) and min(correct, own, rival, absent) >= 0
            and 0 <= kept <= diff <= paired <= n and n - paired <= absent <= 2*(n - paired)
            and correct + own + rival + double + absent == 2*n, "Impossible scene totals")
    # Every differing pair must consume an error. With exactly that many errors
    # none can be outside these pairs, and each pair contains only one.
    require(double == 0 and diff == own + rival and own * rival == 0,
            "Margins do not identify the gated direction")
    sign = 1 if own else -1
    return contrasts(v, "registered", 2*n, [sign]*kept + [0]*(n-kept))


def recovery(r):
    n, positive, negative = (int(r[k]) for k in ("positions", "positive", "negative"))
    require(min(positive, negative) >= 0 and positive + negative <= n
            and positive + negative == int(r["abs_one"]) and int(r["abs_two"]) == 0,
            "Invalid recovery weights")
    status = {"empty": "registered", "masked": "registered_secondary"}[r["before"]]
    row = contrasts(35, status, n, [1]*positive + [-1]*negative + [0]*(n-positive-negative))
    require((row.net, row.tail) == (int(r["net"]), r["exact_two_sided"]), "Recovery mismatch")
    return row


def side(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for r in csv.DictReader(io.StringIO(z.read("switches.csv").decode("ascii"))):
            if int(r["study"]) in (34, 36):
                yield sparse(r)
        for r in csv.DictReader(io.StringIO(z.read("records.csv").decode("ascii"))):
            yield recovery(r)


def feedback(data):
    """v10. Only use totals by history. Do not output history labels."""
    summary = json.loads(data)["primary"]
    groups = [(r["net"], r["pairs"]) for r in summary["by_history"]]
    h = len(groups)
    n = sum(k for _, k in groups)
    test = summary["randomization"]
    require(h == summary["histories"] > 0 and n == summary["pairs"]
            and all(0 < k <= 4 and abs(d) <= k for d, k in groups), "Feedback totals")
    # A net within a history can hide opposite pairs. Only reconstruct weights
    # if every nonzero pair is accounted for by the absolute nets.
    require(sum(abs(d) for d, _ in groups) == test["nonzero_pairs"],
            "Need individual assignment weights")
    deltas = [Fraction(d, abs(d)*k*h) for d, k in groups if d for _ in range(abs(d))]
    effect = sum(deltas, Fraction(0))
    tail = two_sided(deltas)
    require(float(effect) == summary["history_mean"]
            and Fraction(tail) == Fraction(test["extreme"], test["permutations"]),
            "Feedback mismatch")
    return Result(10, "registered", n, n, sum(d for d, _ in groups), effect, tail)


def review(files):
    require(files and set(files) <= PINS.keys(), "Select one or more supported inputs")
    # Verify every supplied file before interpreting any. Both cores count only once.
    blobs = {k: pinned(k, path) for k, path in files.items()}
    results = []
    if "basic" in blobs or "tariff" in blobs:
        results.extend(core(blobs.get("tariff", blobs.get("basic"))))
        if "basic" in blobs and "tariff" in blobs:
            require(list(core(blobs["basic"])) == results, "Core disagreement")
    if "side" in blobs:
        results.extend(side(blobs["side"]))
    if "feedback" in blobs:
        results.append(feedback(blobs["feedback"]))
    return sorted(results, key=lambda r: (r.version, r.status))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for role in PINS:
        parser.add_argument("--" + role, type=Path, metavar="FILE",
                            help="Public v10 summary.json" if role == "feedback" else role + " ZIP")
    files = {k: v for k, v in vars(parser.parse_args()).items() if v is not None}
    try:
        results = review(files)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print("Exact bytes checked for", ", ".join(files))
    if "ledger" in files:
        print("Ledger geometry has no new endpoints. Run its own verify.py separately.")
    if results:
        print("version status units positions net estimate two_sided")
        for r in results:
            print(r.version, r.status, r.units, r.positions, r.net, r.estimate, r.tail or "-")
    print(len(results), "of 14 endpoint rows reconstructed. No package code executed.")


if __name__ == "__main__":
    main()
