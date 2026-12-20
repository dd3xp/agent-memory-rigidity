"""Count actual decisions and physical attempts in the frozen v1 to v35 releases."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
from pathlib import Path
import re

from .runner import load, save


def physical(verification):
    if verification.get("exit_code") != 0 and verification.get("status") not in {"passed", "verified"}:
        raise ValueError("Unverified study")
    for name in ("physical_attempts", "actual_physical_attempts", "formal_physical", "physical_requests",
                 "physical_model_requests", "new_physical_model_requests", "decisions"):
        if type(verification.get(name)) is int:
            return verification[name]
    raise ValueError("Missing attempt count")


def release(path, version, receipts):
    verification = load(path/"verification.json")
    expected = physical(verification)
    if version < 4:
        evidence = path/"result.json"
        data = load(evidence)
        if version < 3 and verification["public_result_sha256"] != sha256(evidence.read_bytes()).hexdigest():
            raise ValueError("Early aggregate hash changed")
        rows = {k: (a["decisions"], a["physical_requests"]) for k, a in data["usage"].items()}
        if sum(d for d, _ in rows.values()) != data["decision_calls"] or data["physical_model_requests"] != expected:
            raise ValueError("Usage and confirmation disagree")
    else:
        evidence = path/"model-decisions.json"
        decisions, attempts, slots = Counter(), Counter(), set()
        for item in load(evidence):
            model = item["model"]
            key = item["slot"]
            if key in slots or not item["physical_attempts"]:
                raise ValueError("Duplicated decision or missing attempts")
            slots.add(key)
            decisions[model] += 1
            for attempt in item["physical_attempts"]:
                token = attempt["receipt_sha256"]
                if not re.fullmatch("[0-9a-f]{64}", token) or token in receipts:
                    raise ValueError("Missing or duplicated attempt receipt")
                receipts.add(token)
                attempts[model] += 1
        rows = {model: (count, attempts[model]) for model, count in decisions.items()}
    if sum(p for _, p in rows.values()) != expected or any(d < 1 or d > p for d, p in rows.values()):
        raise ValueError("Physical count differs from archived verification")
    return dict(version=version, evidence=evidence.name, sha256=sha256(evidence.read_bytes()).hexdigest(),
                models={m: dict(decisions=d, attempts=p) for m, (d, p) in rows.items()})


def inventory(root):
    """Early studies give per-model aggregates. Later studies expose per-attempt receipt hashes."""
    releases, receipts, seen = {}, set(), Counter()
    for path in sorted(root.glob("release-v*-*")):
        match = re.fullmatch(r"release-v([0-9]+)-.+", path.name)
        if not match or not 1 <= int(match[1]) <= 35:
            continue
        v = int(match[1])
        seen[v] += 1
        releases[path.name] = release(path, v, receipts)
    if seen != Counter([*range(1, 36), 2, 2, 2, 2, 2]):
        raise ValueError("The v1 to v35 inventory requires all 40 release directories")
    totals = {}
    for row in releases.values():
        for name, c in row["models"].items():
            item = totals.setdefault(name, dict(versions=set(), releases=0, decisions=0, attempts=0))
            item["versions"].add(row["version"])
            item["releases"] += 1
            item["decisions"] += c["decisions"]
            item["attempts"] += c["attempts"]
    for item in totals.values():
        item["versions"] = sorted(item["versions"])
    return dict(scope="release-v1 through release-v35 only. No pilots, probes or author recharges.",
                early_aggregate_releases=8, unique_receipts_v4_onward=len(receipts),
                decisions=sum(t["decisions"] for t in totals.values()),
                attempts=sum(t["attempts"] for t in totals.values()), models=totals, releases=releases)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("releases", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, inventory(args.releases))
