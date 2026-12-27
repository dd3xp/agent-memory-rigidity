"""Evaluation only. Keep the original orders private and lost decisions missing."""

from research.build_reuse import canonical, digest
from . import distant49_design as design
from .distant49_trial import freeze

STUDY = "release-v50-distant-transfer"
PARENT = "f00ab24d63aad2f3e4e4b715b7529e7d27920422"
CARRIED = 9
ADMITTED = 6
CAP = 2 * len(design.CONDITIONS) * ADMITTED
ATTEMPT_CAP = CAP + 24


def lock(plan, histories, allocation, previous_slots):
    """Validate coverage of both acquisition prefixes before making any test request."""
    allowed = design.allowed_slots(plan)
    prior = set(previous_slots)
    if len(prior) != 32 or len(previous_slots) != 32 or any(
            x not in allowed or allowed[x]["phase"] != "acquisition" for x in prior):
        raise ValueError("Attempted slots differ or include a test")
    groups = []
    lengths = []
    for g in plan["schedule"]:
        attempts = [slot in prior for slot in g["acquisition"]]
        if attempts != sorted(attempts, reverse=True):
            raise ValueError("Non-prefix acquisition")
        lengths.append(sum(attempts))
        if all(attempts):
            groups.append(g)
    if sorted(lengths) != [0]*12 + [1, 2, 2] + [3]*CARRIED:
        raise ValueError("Acquisition coverage mismatch")
    if len(groups) != CARRIED or len(histories) != CARRIED:
        raise ValueError("Complete histories changed")
    restricted = dict(plan, schedule=groups)
    requests, pin = freeze(restricted, histories, allocation)
    owners = {e["owner"] for e in pin["enrollment"] if e["admitted"]}
    if len(owners) != ADMITTED or len(requests) != CAP or prior.intersection(requests):
        raise ValueError("Different transfer cohort or repeat exposure")
    # Each owner's eight pairs form one contiguous block in the original order.
    ordered = [x["slot"] for g in groups if g["owner"] in owners for x in g["sequence"]]
    if len(ordered) != CAP or set(ordered) != set(requests):
        raise ValueError("Incomplete decisions")
    pin.update(study=STUDY, order=ordered)
    return {s: requests[s] for s in ordered}, pin


def bounds(plan, pin, allocation, observed_old):
    """Sharp marginal ranges over missing binary decisions for the six eligible histories.

    Input is a terminal prefix of verified old-choice indicators. Never treat a
    missing transport response as a submitted decision or as a behavioral zero.
    """
    slots = design.allowed_slots(plan)
    arms = design.assign(plan, allocation)
    owners = [e["owner"] for e in pin["enrollment"] if e["admitted"]]
    sequence = [x["slot"] for g in plan["schedule"] if g["owner"] in owners
                for x in g["sequence"]]
    if (pin["study"] != STUDY or len(owners) != ADMITTED or len(sequence) != CAP
            or pin["order"] != sequence or set(pin["hashes"]) != set(sequence)
            or pin["assignment_sha256"] != digest(canonical(allocation))
            or list(observed_old) != sequence[:len(observed_old)]
            or any(type(y) is not bool for y in observed_old.values())):
        raise ValueError("Invalid prefix, schedule or treatment allocation")

    def interval(regimes, weights, denominator):
        lower = upper = 0
        for slot in sequence:
            cell = slots[slot]
            w = regimes.get(cell["changed"], 0) * weights.get(cell["width"], 0)
            if arms[slot] == "facts":
                w = -w
            if slot in observed_old:
                lower += w * int(observed_old[slot])
                upper += w * int(observed_old[slot])
            else:
                lower += min(w, 0)
                upper += max(w, 0)
        return [lower / denominator, upper / denominator]

    slope = dict(zip(design.WIDTHS, design.WEIGHTS, strict=True))
    result = {"observed": len(observed_old), "planned": CAP}
    for key, signs in (("stable", {False: 1}), ("changed", {True: 1}),
                       ("difference", {False: -1, True: 1})):
        result[key] = dict(
            slope=interval(signs, slope, 10 * ADMITTED),
            levels=[interval(signs, {w: 1}, ADMITTED) for w in design.WIDTHS],
            adjacent=[interval(signs, {b: 1, a: -1}, ADMITTED)
                      for a, b in zip(design.WIDTHS, design.WIDTHS[1:])],
        )
    return result
