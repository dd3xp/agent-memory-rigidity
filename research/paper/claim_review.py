"""Crosswalk study-specific denominators. Never pool rows or replace the original tests."""

from fractions import Fraction
from hashlib import sha256

from . import aggregate_review, initial_attempts, opposed_workflows, precommitment_costs, unit_sources
from .acquisition_roles import FOLLOWUP, SERIES, UNITS, encode, read, require, rows
from .acquisition_roles import DATA as ACQUISITION
from .evidence_units import exact_tail
from .feedback_opportunities import feedback
from .opposed_sources import DATA, registration, release

# This is the author review roster, not every protocol in the repository.
SEPARATE = (10, 34, 35, 36)
PRIMARY_UNITS = {2: "layout_pair", 28: "scene", 40: "scene", 41: "scene", 42: "changed_scene",
                 43: "changed_pair", 44: "reversed_multiple_pair", 45: "reversed_multiple_pair",
                 46: "two_history_scene"}


def pin(version):
    if version == 2:
        path = FOLLOWUP / "commitment-plan.json"
        result = read(FOLLOWUP / "result.json")
        require(result["commitment_plan_sha256"] == sha256(path.read_bytes()).hexdigest() and
                result["study"] == read(path)["study"], "Cross-version plan")
    else:
        path = registration(version)
        protocol = read(path)
        require(protocol["study"] == release(version).name, "Study and protocol mismatch")
        if version != 10:
            fingerprint = sha256((release(version) / "plan.json").read_bytes()).hexdigest()
            require(protocol["plan_sha256"] == fingerprint, "Schedule and protocol mismatch")
    return dict(protocol=path.name, protocol_sha256=sha256(path.read_bytes()).hexdigest())


def endpoint(version, label, grade, unit, planned, observed, denominator, net, tail, *,
             effect=None, weights="per_position"):
    require(0 < observed <= planned and denominator >= observed, "Incompatible denominators")
    require((grade in ("descriptive", "stopped")) == (tail == ""), "Inadmissible tail")
    if grade == "stopped":
        require(observed < planned, "No missing assignments")
    if grade != "stopped" and version != 10:
        require(planned == observed, "Unexpected incomplete contrast")
    if tail:
        require(0 < Fraction(tail) <= 1, "Invalid tail")
    return dict(version=version, core_kit=int(version in SERIES), endpoint=label, status=grade,
                assignment_unit=unit, candidate_units=planned, included_units=observed,
                positions=denominator, raw_net=net, weighting=weights,
                estimate=str(Fraction(net, denominator) if effect is None else effect),
                two_sided=str(tail), **pin(version))


def core():
    units = {r["study"]: r for r in rows(UNITS)}
    roles = rows(ACQUISITION / "roles.csv")
    require(tuple(int(r["version"]) for r in roles) == SERIES and
            set(units) == {r["study"] for r in roles}, "Incorrect kit roster")
    for role in roles:
        n = int(role["version"])
        row = units[role["study"]]
        require(int(role["assigned"]) + int(role["controls"]) == int(row["evaluation_records"]),
                "Exposure/control count")
        require(int(row["source_uses"]) == int(role["used"]), "Source denominator")
        yield endpoint(n, row["endpoint"], row["analysis"], PRIMARY_UNITS[n],
                       int(row["planned_scenes"]), int(row["scenes"]), int(row["opportunities"]),
                       int(row["net"]), row["design_tail"])


def bank_endpoint(v, key="primary"):
    reg = read(release(v) / "analysis/scores.json")["registered"]
    if v == 35:
        reg = reg[key]["test"]
        label = "empty_to_full" if key == "primary" else "masked_to_full"
        unit, denom = "stale_triplet", reg["n"]
        label += "_directional_recovery"
    else:
        require(key == "primary", "Unsupported contrast")
        label = "own_minus_rival_given_off"
        unit, denom = "scene", 2 * reg["n"]
    tail = exact_tail([reg["counts"][str(i)] for i in range(-2, 3)])
    require(tail == Fraction(reg["extreme"], reg["assignments"]) and
            float(tail) == reg["two_sided_p"], "Published tail mismatch")
    return endpoint(v, label, "registered" if key == "primary" else "registered_secondary",
                    unit, reg["n"], reg["n"], denom, reg["net"], tail)


def endpoints():
    by_study = {r["version"]: [r] for r in core()}
    f = feedback()
    net = f["total"]["procedure", "repeat"] - f["total"]["facts", "repeat"]
    by_study[10] = [endpoint(10, "obsolete_after_rejection", "registered", "eligible_feedback_pair",
                             sum(f["counts"]["changed"].values()), f["pairs"], f["pairs"], net, f["p"],
                             effect=f["effect"], weights="equal_eligible_history")]
    by_study[34] = [bank_endpoint(34)]
    by_study[35] = [bank_endpoint(35), bank_endpoint(35, "secondary")]
    by_study[36] = [bank_endpoint(36)]
    require(set(by_study) == set(SERIES) | set(SEPARATE), "Panel coverage")
    return [row for v in sorted(by_study) for row in by_study[v]]


def derived():
    return {**opposed_workflows.products(), "endpoints.csv": encode(endpoints())}


def check():
    unit_sources.check_public_release()
    aggregate_review.cross_tables()
    precommitment_costs.verify()
    for name, data in initial_attempts.products().items():
        require((ACQUISITION / name).read_bytes() == data, "Initial attempt mismatch")
    for name, data in derived().items():
        require((DATA / name).read_bytes() == data, f"Different counts in {name}")


if __name__ == "__main__":
    check()
    print("Verified 9 kit studies plus 4 targeted controls and all 17 schedule classifications.")
    print("Private note delivery and exact request identity still require separate evidence.")
