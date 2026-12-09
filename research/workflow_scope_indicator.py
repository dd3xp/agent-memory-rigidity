"""Verify the single factual scope field and pair the measured first calls."""

from hashlib import sha256
from pathlib import Path
import json

FIELD = "historical_workflow_priors_match_current_priors"


def verified_scope_file(root, descriptor, unaugmented, matches):
    """Read a priced report and prove that its only content change is the scope field."""
    root = Path(root).resolve()
    path = (root / descriptor["path"]).resolve()
    if root not in path.parents:
        raise ValueError("The verified report must be inside its experiment")
    raw = path.read_bytes()
    if len(raw) != descriptor["bytes"] or len(raw) != unaugmented["charged_read_bytes"]:
        raise ValueError("Comparing scope must preserve the physical read charge")
    if sha256(raw).hexdigest() != descriptor["sha256"]:
        raise ValueError("The observed scope report differs from the frozen bytes")
    decoded = json.loads(raw)
    if type(matches) is not bool or decoded != {**unaugmented["table"], FIELD: matches}:
        raise ValueError("The scope report changed original evidence")
    return {**descriptor, "path": str(path)}


def compare_first_reads(augmented, originals, assignments):
    base = {row["case_id"]: row for row in originals}
    if len(augmented) != len(assignments) or {r["case_id"] for r in augmented} != set(assignments):
        raise ValueError("The scope experiment is outside its matched original cases")
    pairs = {}
    for trial in augmented:
        key = trial["case_id"]
        old = base[key]
        proof = assignments[key]
        for field in ("model", "layout", "profile", "arm", "world", "charged_table_bytes"):
            if trial[field] != old[field]:
                raise ValueError(f"The factual scope comparison changed {field}")
        if (old["request_sha256"] != proof["original_request_sha256"]
                or old["first_choice"] != proof["unaugmented_original_choice"]
                or old["first_optimal"] != proof["unaugmented_original_first_optimal"]
                or trial["table_file_sha256"] != proof["scope_table"]["sha256"]):
            raise ValueError("A first action or current scope table is linked to the wrong trace")
        pairs.setdefault(trial["model"], {}).setdefault(trial["profile"], []).append({
            "layout": trial["layout"], "historical_prior_matches": proof["scope_matches"],
            "unaugmented_optimal": old["first_optimal"], "scope_indicator_optimal": trial["first_optimal"],
            "scope_only_correct": trial["first_optimal"] and not old["first_optimal"],
            "scope_only_wrong": old["first_optimal"] and not trial["first_optimal"],
            "choice_changed": trial["first_choice"] != old["first_choice"],
        })
    return pairs