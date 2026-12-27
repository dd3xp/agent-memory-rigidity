"""Standalone v26-v33 arithmetic check. Takes only the sibling counts.json."""
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path

PIN = "8fbab5408db8d82e407c316ca024e073ed6fad49d91e253aa437cf27531eb12b"
BINS = (-2, -1, 0, 1, 2)
# Version: planned exchange units, eligible units, decisions per eligible unit
# contributing to the endpoint, all enrolled evaluation decisions (including controls).
DESIGN = {
    26: (96, 96, 2, 256), 27: (64, 64, 2, 192), 28: (32, 32, 2, 160),
    29: (32, 32, 4, 192), 30: (64, 48, 2, 144), 31: (32, 32, 2, 192),
    32: (32, 32, 4, 192), 33: (32, 32, 2, 128),
}


def need(ok, why):
    if not ok:
        raise ValueError(why)


def counts(values, n):
    need(len(values) == n and all(type(x) is int and 0 <= x <= 192 for x in values),
         "Bad count or table dimension")


def tail(hist):
    """Coefficients of product(1 + x**abs(d)). Zero units double the mass."""
    counts(hist, 5)
    need(1 <= sum(hist) <= 192, "Bad exchange count")
    observed = sum(d*n for d, n in zip(BINS, hist))
    coeff = [1]
    for d, n in zip(BINS, hist):
        for _ in range(n):
            coeff.extend([0] * abs(d))
            for j in range(len(coeff) - 1, abs(d) - 1, -1):
                coeff[j] += coeff[j - abs(d)]
    total = 1 << sum(hist)
    need(sum(coeff) == total, "Lost assignment mass")
    extreme = sum(c for i, c in enumerate(coeff) if abs(2*i - len(coeff) + 1) >= abs(observed))
    return dict(net=observed, two_sided_p=str(Fraction(extreme, total)))


def measure(version, grid):
    """Rows and columns are signed components, ordered -1, 0, +1."""
    need(len(grid) == 3, "Expected three rows")
    joint, split = [0]*5, [0]*5
    for i, row in enumerate(grid, -1):
        counts(row, 3)
        for j, n in enumerate(row, -1):
            if version not in (28, 32):
                need(not n or (i >= 0 and j <= 0), "Invalid binary comparison")
            joint[i + j + 2] += n
            split[i + 2] += n
            split[j + 2] += n
    _, eligible, _, _ = DESIGN[version]
    need(sum(joint) == eligible, "Lost an exchange unit")
    result = dict(signed=joint, **tail(joint))
    result["denominator"] = eligible * (2 if version == 28 else 1)
    if version in (28, 32):
        # These extra sign flips were never randomized. A counterexample only.
        broken = tail(split)
        need(broken["net"] == result["net"], "Changed numerator")
        result["invalid_split"] = dict(signed=split, **broken)
    return result


def verify(report):
    need(report["model_calls"] == 0 and report["post_hoc"] is True, "Wrong scope")
    need(set(report["studies"]) == {str(v) for v in DESIGN}, "Wrong roster")
    need(report["bins"] == list(BINS) and report["component_bins"] == [-1, 0, 1],
         "Wrong bin order")
    for v, (planned, eligible, size, total) in DESIGN.items():
        row = report["studies"][str(v)]
        need(row["planned"] == planned and row["eligible"] == eligible, "Wrong enrollment")
        need(row["decisions"] == total and row["primary"] == size*eligible, "Wrong positions")
        need(row["outside_primary"] == total - size*eligible, "Lost comparison context")
        h = row["histories"]
        counts([h[k] for k in ("listed", "qualified", "used", "reused_from_32")], 4)
        need(0 < h["used"] <= h["qualified"] <= h["listed"], "Invalid author counts")
        need(h["reused_from_32"] == (h["used"] if v == 33 else 0), "Bad source attribution")
        if v == 33:
            need(h["used"] == report["studies"]["32"]["histories"]["used"], "Lost authors")
        for field, n in (("all_outcomes", total), ("primary_outcomes", size*eligible)):
            values = row[field]
            need(set(values) == {"fresh_ok", "fresh_rejected", "direct", "empty",
                                 "not_published", "unparsed"}, "Missing category")
            counts(list(values.values()), 6)
            need(sum(values.values()) == n, "Missing settled decisions")
        need(all(n <= row["all_outcomes"][k] for k, n in row["primary_outcomes"].items()),
             "Outcomes outside evaluation")
        need(row["result"] == measure(v, row["components"]), "Mismatch in v" + str(v))
    return report["studies"]


def check_file(path):
    raw = Path(path).read_bytes()
    need(sha256(raw).hexdigest() == PIN, "Wrong counts.json bytes")
    return verify(json.loads(raw))


def main():
    for v, row in check_file(Path(__file__).with_name("counts.json")).items():
        r = row["result"]
        print(f"v{v}  units {row['eligible']}  {r['net']:+d}/{r['denominator']}  p={r['two_sided_p']}")


if __name__ == "__main__":
    main()
