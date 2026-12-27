"""Public ranges for assignments of aggregate literal counts, with no record joins."""
from hashlib import sha256
import json
from pathlib import Path
import runpy


HERE = Path(__file__).resolve().parent
BENCH = HERE.parents[1]
decoder = runpy.run_path(str(HERE / "recovery.py"))
transfer = runpy.run_path(str(HERE.parent / "note-transfer" / "transfer.py"))
V47, V48 = decoder["INPUTS"]


def public_margins(snapshots):
    """Allowlist for the actual feature counts. Never expose linked outcomes."""
    return {
        V47: {"authors": snapshots[V47]["features"]["authors"],
              "complete": snapshots[V47]["features"]["complete"]},
        V48: {"authors": snapshots[V48]["features"]["authors"],
              "complete": snapshots[V48]["features"]["complete"],
              "rankable_groups": snapshots[V48]["rankable"]},
    }


def outside(counts, complete):
    """Smallest and largest possible event counts outside the complete subset."""
    values = sorted(k for k, n in enumerate(counts) for _ in range(n))
    if not 0 <= complete <= len(values):
        raise ValueError("Invalid number of complete notes")
    remaining = len(values) - complete
    return [sum(values[:remaining]), sum(values[complete:])]


def v47_bounds(recurrence, evidence, features):
    if not recurrence["changed_multiple_only"]:
        raise ValueError("Use the repriced multi-solution cells")
    freq = recurrence["recurrence"]["procedure"]["reuse_0_1_2_3"]
    total = sum(i * n for i, n in enumerate(freq))
    if (sum(freq) != features["authors"] or len(freq) != 4
            or evidence["histories"] != features["authors"] or evidence["widths"] != [2, 8, 16]
            or sum(v[0] for v in evidence["old_vs_optimal"]) != total
            or evidence["always_histories"] != freq[-1]):
        raise ValueError("Old choices and matched costly deliveries must coincide")
    return {"matched_expensive_old": total,
            "outside_complete": outside(freq, features["complete"]),
            "three_time_histories": freq[-1],
            "three_time_outside_complete": outside([sum(freq[:-1]), freq[-1]], features["complete"])}


def possible_differences(weights, ranked):
    """Orient the rankable blocks in either direction. Others contribute zero."""
    if not 0 <= ranked <= len(weights):
        raise ValueError("Invalid coverage")
    support = {(0, 0)}
    for w in weights:
        support = {(used + abs(s), v + s * w) for used, v in support
                   for s in (-1, 0, 1) if used + abs(s) <= ranked}
    return {v for used, v in support if used == ranked}


def v48_bounds(counts, diagnostic, features):
    n = counts["enrollment"]["distinct"]
    if features["authors"] != 2 * n:
        raise ValueError("Mismatched writer denominator")
    # Only the number of histories with a nonzero literal ranking is released.
    # Use one orientation per history in BOTH widths, even when they disagree.
    ranked = features["rankable_groups"]
    shapes = set()
    for pairs, _ in transfer["compatible"](counts, diagnostic):
        contrasts = [(sum(transfer["jobs"](lo)), sum(transfer["jobs"](hi))) for lo, hi in pairs]
        shapes.add(tuple(sorted((abs(a), abs(b), abs(a + b)) for a, b in contrasts)))
    if not shapes:
        raise ValueError("No compatible v48 outcomes")
    out = {}
    for i, label in enumerate(("8", "16", "both")):
        values = set()
        for shape in shapes:
            values.update(possible_differences([v[i] for v in shape], ranked))
        out[label] = {"possible_numerators": sorted(values),
                      "denominator": (8 if label == "both" else 4) * n}
    return out


def project(margins):
    paths = [BENCH / V47 / "recurrence.json", HERE.parent / "openness-evidence" / "counts.json",
             BENCH / V48 / "counts.json", BENCH / V48 / "diagnostic.json"]
    panels, facts, counts, check = [json.loads(p.read_bytes()) for p in paths]
    return {
        "scope": "retrospective, no held-out direction or individual text released",
        "source_sha256": {p.relative_to(BENCH).as_posix(): sha256(p.read_bytes()).hexdigest()
                          for p in paths},
        "public_geometry": decoder["public_projection"](),
        "observed_margins": margins,
        "possible_from_published_counts": {
            V47: v47_bounds(panels, facts["results"]["47"], margins[V47]),
            V48: v48_bounds(counts, check, margins[V48]),
        },
    }


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(HERE.parents[3]))
    saved = json.loads((HERE / "counts.json").read_bytes())
    if project(saved["observed_margins"]) != saved:
        raise SystemExit("Public calculation mismatch")
    print("v47/v48 projections verified conditional on the published feature margins")
