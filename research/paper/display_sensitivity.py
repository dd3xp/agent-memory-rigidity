"""Retrospective sensitivity of an existing display, not project-wide inference."""

from fractions import Fraction
from hashlib import sha256

from .acquisition_roles import DATA as ACQUISITION, encode, read, require, rows
from .opposed_sources import DATA, SOURCE, registration, release
from .release_inventory import ENDPOINTS, OUT, check as check_inventory

ALPHA = Fraction(1, 20)


def adjusted(values):
    """Bonferroni, Holm and maximum Bonferroni multiplicity, in original order."""
    require(values and all(isinstance(p, Fraction) and 0 < p <= 1 for p in values),
            "Expected positive exact probabilities")
    m = len(values)
    output = [None] * m
    running = Fraction(0)
    for rank, i in enumerate(sorted(range(m), key=values.__getitem__)):
        p = values[i]
        running = max(running, min(Fraction(1), (m-rank)*p))
        output[i] = (min(Fraction(1), m*p), running, ALPHA // p)
    return output


def sensitivity(panel):
    """Keep even the rows without a valid test. Count both v35 contrasts once each."""
    keys = {(r["version"], r["status"]) for r in panel}
    require(len(keys) == len(panel), "Repeated contrast")
    values = []
    for row in panel:
        label = row["status"]
        require(label in {"registered", "registered_secondary", "descriptive", "stopped"},
                "Unknown status")
        has_test = label in {"registered", "registered_secondary"}
        require(bool(row["two_sided"]) == has_test, "Missing or invented test")
        if has_test:
            if row["version"] == "10":
                # Randomization follows a real rejection. No missing trials in the eligible set.
                require((row["assignment_unit"], int(row["candidate_units"]),
                         int(row["included_units"])) == ("eligible_feedback_pair", 64, 28)
                        and read(release(10) / "analysis/summary.json")["primary"]["pairs"] == 28,
                        "Check pre-assignment eligibility")
            else:
                require(row["candidate_units"] == row["included_units"], "Partial study")
            values.append(Fraction(row["two_sided"]))
    corrected = iter(adjusted(values))
    for row in panel:
        b, h, m = next(corrected) if row["two_sided"] else ("", "", "")
        yield dict(version=row["version"], status=row["status"], endpoint=row["endpoint"],
                   estimate=row["estimate"], original=row["two_sided"], bonferroni=b,
                   holm=h, largest_m_at_five_percent=m)


def compare_designs():
    # Independently check which comparison types and sources are being repeated.
    coverage = rows(DATA / "coverage.csv")
    require([int(r["version"]) for r in coverage] == list(range(26, 43)), "Coverage")
    opposite = [int(r["version"]) for r in coverage if r["comparison"] == "opposed_sides"]
    require(opposite == [28, 34, 35, 36, 40, 41], "Unreviewed comparison")
    for v in opposite:
        plan = read(release(v) / "plan.json")
        require(plan.get("history_source", plan["study"]) == release(SOURCE.get(v, v)).name,
                "Check reused histories")
    require(SOURCE == {35: 34, 36: 34, 41: 40}, "Source roster")
    raw = [read(registration(v)) for v in (44, 45, 46)]
    base, attempt, exchange = raw
    require(attempt["prior_protocol_sha256"] == sha256(registration(44).read_bytes()).hexdigest()
            and all(base[k] == attempt[k] for k in ("primary", "test"))
            and exchange["primary"] != base["primary"], "Price estimands")
    panels = {int(r["version"]): r for r in rows(ACQUISITION / "roles.csv")}
    for v, used in ((44, 6), (45, 6), (46, 12)):
        r = panels[v]
        require((int(r["source_version"]), int(r["used"]), int(r["reused"])) == (v, used, 0),
                "Price panel reuse")
    points = rows(ENDPOINTS)
    require({int(r["version"]) for r in points if 26 <= int(r["version"]) <= 41} == set(opposite),
            "Did not include all opposed comparisons")
    terms = [(r["endpoint"], int(r["candidate_units"]), int(r["included_units"]))
             for r in points if int(r["version"]) >= 44]
    require(terms == [("costly_old_note_minus_off", 18, 18),
                      ("costly_old_note_minus_off", 18, 16),
                      ("costly_old_high_minus_low", 36, 36)], "Price endpoint changed")


def check():
    folders = check_inventory()
    compare_designs()
    panel = rows(ENDPOINTS)
    stats = list(sensitivity(panel))
    tested = [r for r in stats if r["original"]]
    require(len(stats) == 14 and len(tested) == 12, "Unexpected display")
    require(encode(stats) == (OUT / "sensitivity.csv").read_bytes(), "Changed results")
    print(folders, "public folders,", len(stats), "displayed endpoints,", len(tested), "tests")
    for col in ("original", "bonferroni", "holm"):
        print(col, sum(Fraction(row[col]) <= ALPHA for row in tested), "at 0.05")


if __name__ == "__main__":
    check()
