"""Verify the paired correctness-handoff comparison against the local archive."""

import argparse
import base64
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path

GUARANTEE = "Guarantee a correct current release in every possible state, then minimize expected physical bytes."


def read(path):
    return json.loads(path.read_bytes())


def verified(stage):
    report = stage / "report.json"
    check = read(stage / "verification.json")
    if check["status"] != "verified" or sha256(report.read_bytes()).hexdigest() != check["sha256"]:
        raise ValueError(f"The original report digest differs in {stage.name}")
    return read(report)


def request(job):
    raw = base64.b64decode(job["body_b64"], validate=True)
    if sha256(raw).hexdigest() != job["request_sha256"]:
        raise ValueError("An archived request payload changed.")
    packet = json.loads(raw)
    message, = packet["input"]
    content, = message["content"]
    if message["role"] != "user" or content["type"] != "input_text":
        raise ValueError("The experiment input envelope changed.")
    body = json.loads(content["text"])
    content["text"] = body
    return packet, body


def verify(archive):
    original = archive / "build-mixed-cost-revision-20261208"
    stage = archive / "build-guarantee-handoff-20261208"
    previous_report = verified(original)
    actual_report = verified(stage)
    previous = {row["id"]: row for row in read(original / "revision-continuation" / "batch.json")["requests"]}
    skipped = {row["execution"]["id"] for row in previous_report["mixed_outcomes"]
               if row["consulted_catalog"] is False}
    batch = read(stage / "handoff-paired" / "batch.json")["requests"]
    rows = {row["id"]: row for row in actual_report["rows"]}
    paired = defaultdict(dict)
    for job in batch:
        pair = paired[job["previous_slot"]]
        if job["arm"] in pair:
            raise ValueError("A selected case has a duplicate condition.")
        pair[job["arm"]] = job
        result = rows[job["id"]]
        guaranteed = result["exact"] and result["source_reads"] == 8
        attempted = any(action["action"] == "adopt" for action in result["trace"])
        if (result["request_sha256"] != job["request_sha256"]
                or result["guaranteed_correct_without_catalog"] != guaranteed
                or result["attempted_blind_adoption"] != attempted):
            raise ValueError("A recorded outcome or correctness claim changed.")
    if set(paired) != skipped or len(skipped) != actual_report["paired_cases"] or len(rows) != 2 * len(skipped):
        raise ValueError("The expected set of actual skipped cases does not match.")
    for key, pair in paired.items():
        base = pair["baseline"]
        if base["request_sha256"] != previous[key]["request_sha256"]:
            raise ValueError("The control payload differs from the previous real request.")
        baseline, base_body = request(base)
        treatment, revised_body = request(pair["guarantee_retained"])
        if ("actual_catalog_result" in base_body["task"] or base_body["task"]["completed_first_step"]["decision"]
                != "make_plan_without_catalog"):
            raise ValueError("A control request contains different observed information.")
        if revised_body["task"].pop("carried_forward_correctness_requirement") != GUARANTEE or treatment != baseline:
            raise ValueError("The treatment differs beyond the single correctness requirement.")
    print(json.dumps({"verified_pairs": len(paired), "verified_routes": len(rows),
                      "actual_model_requests": actual_report["actual_physical_requests"],
                      "model_calls_for_this_check": 0}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive-root", type=Path, default=Path(".runs"))
    verify(parser.parse_args().archive_root)