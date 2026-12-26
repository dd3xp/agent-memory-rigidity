"""Public cross-checks of aggregate acquisition, exposure and decision counts.

The private checks of request digests and original workflow text cannot be
recreated from the aggregates. They enter as explicit attestations.
"""
from collections import Counter
from pathlib import Path
import csv
import io
import json

ROOT = Path(__file__).resolve().parents[1] / "benchmark-results"
DATA = ROOT / "identification-controls" / "acquisition-roles"
UNITS = DATA.parent / "evidence-units" / "units.csv"
DONOR = ROOT / "release-v2-replication-20261209"
FOLLOWUP = ROOT / "release-v2-commitment-cost-20261209"
SERIES = (2, 28, 40, 41, 42, 43, 44, 45, 46)
NUMBERS = (
    "acquired", "eligible", "old_delivered", "used", "reused", "author_calls", "reader_calls",
    "assigned", "controls", "matched", "unmatched", "diagnostic", "failures", "recovered",
    "blocked", "high_echo",
)


def require(ok, why):
    if not ok:
        raise ValueError(why)


def read(path):
    return json.loads(path.read_bytes())


def rows(path):
    with path.open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


def encode(records):
    buf = io.StringIO()
    out = csv.DictWriter(buf, fieldnames=list(records[0]), lineterminator="\n")
    out.writeheader()
    out.writerows(records)
    return buf.getvalue().encode("utf8")


def release(n):
    if n == 2:
        return FOLLOWUP
    folder, = ROOT.glob(f"release-v{n}-*")
    return folder


def check_transfer(x):
    plan = read(FOLLOWUP / "commitment-plan.json")
    donor = read(DONOR / "result.json")
    test = read(FOLLOWUP / "result.json")
    require(donor["author"] == x["author"] != x["reader"] == plan["reader"] == test["reader"],
            "Transfer roles differ")
    require(x["identity"] == "receipt" and x["pairing"] == "initial_digest", "GPT evidence type")
    require(x["acquired"] == len(donor["learning"]) == x["eligible"], "Donor count")
    require(x["old_delivered"] == sum(y["exact"] for h in donor["learning"] for y in h["outcomes"]),
            "Donor deliveries")
    require(x["author_calls"] == donor["physical_learning_requests"] == 4 * x["acquired"],
            "Charge only acquisition in the donor run")
    require(x["reader_calls"] == test["physical_model_requests"] == sum(e["decisions"] for e in test["episodes"]),
            "Follow-up decisions")
    require(x["high_echo"] == x["reader_calls"] + x["author_calls"], "Normalized effort receipts")
    require(x["used"] == len(set(plan["source_cohorts"])) == test["cohorts"], "Selected histories")
    counts = Counter((r["phase"], r["arm"]) for r in test["episodes"])
    expected = {("principal", arm): plan["principal_limit"] // 2 for arm in ("facts", "solidified")}
    expected.update({("conditional", arm): test["conditional_tasks"] // 2 for arm in ("facts", "solidified")})
    require(counts == expected and x["diagnostic"] == test["conditional_tasks"] <= plan["conditional_limit"],
            "Fixed-prefix episodes must stay separate")
    require(x["assigned"] == x["controls"] == len(test["episodes"]) // 2, "Transfer arms")


def public_arms(n, folder):
    """Observed decisions, excluding the marginal totals in the last table."""
    if n <= 42:
        records = rows(folder / "analysis" / "decisions.csv")
        key = "source" if n == 28 else "writer"
        controls = sum(not x[key] for x in records)
        return len(records) - controls, controls, len({x[key] for x in records if x[key]})
    if n == 43:
        pairs = rows(folder / "analysis" / "pairs.csv")
        require(all(p["note_slot"] and p["off_slot"] for p in pairs), "Missing pair")
        return len(pairs), len(pairs), len({p["owner"] for p in pairs})
    if n == 44:
        pairs = sum(int(x["pairs"]) for x in rows(folder / "outcomes.csv"))
        return pairs, pairs, None
    if n == 45:
        arms = rows(folder / "execution-counts.csv")
    else:
        arms = [x for x in rows(folder / "actions.csv")
                if x["width"].isdigit() and x["prices"] in ("stable", "changed")]
    off = sum(int(x["n"]) for x in arms if x["arm"] == "off")
    return sum(int(x["n"]) for x in arms) - off, off, None


def check_native(x):
    n = x["version"]
    folder = release(n)
    plan = read(folder / "plan.json")
    require(x["author"] == x["reader"] == plan["model"], "Native roles differ")
    require(x["identity"] == "native" and x["pairing"] == "structured_input", "Native evidence type")
    require(x["high_echo"] == x["diagnostic"] == 0, "No native effort echo or conditional arm")
    schedule = plan["schedule"]
    if n in (28, 40, 41, 42):
        origins = len({source for g in schedule for source in g["sources"]})
    elif n == 46:
        origins = sum(len(g["writers"]) for g in schedule)
    else:
        origins = len(schedule)
    require(x["acquired"] + x["reused"] == origins, "Acquisition schedule")
    require(x["author_calls"] == 3 * x["acquired"], "Two old decisions and one write")
    require(x["reader_calls"] == x["assigned"] + x["controls"], "One decision per evaluation")
    on, off, count = public_arms(n, folder)
    require((on, off) == (x["assigned"], x["controls"]), "Observed native inputs")
    require(count is None or x["used"] == count, "Assigned author count")
    scheduled = sum(len(g["sequence"]) for g in schedule)
    gaps = scheduled - on - off
    require(gaps == {42: 80, 45: 17}.get(n, 0), "Eligibility and interruption differ")
    if n == 42:
        require(x["eligible"] == 7 and x["used"] == 4, "Require a complete eligible group")
    else:
        require(x["eligible"] == x["acquired"] and x["used"] == origins, "Unused native history")
    total = x["author_calls"] + x["reader_calls"]
    if n <= 43:
        v = read(folder / "verification.json")
        calls = read(folder / "model-decisions.json")
        require(total == len(calls) == v["identity_verified"] == v["high_requests"]
                and v["high_echoes"] == 0, "Native receipt counts")
        require(all(d["model"] == plan["model"] and d["reported_effort"] is None for d in calls),
                "Receipt model or effort")
    require(total + x["failures"] <= plan["attempt_cap"], "Physical cap exceeded")
    if n == 45:
        require(total + x["failures"] == plan["attempt_cap"], "Interrupted at the cap")


def validate(data, units):
    records = data["studies"]
    require([x["version"] for x in records] == list(SERIES), "Wrong series")
    require(len(records) == len(units), "Missing evidence unit")
    by_version = {x["version"]: x for x in records}
    for x, unit in zip(records, units, strict=True):
        n = x["version"]
        require(all(type(x[key]) is int and x[key] >= 0 for key in NUMBERS), "Invalid count")
        require(x["study"] == unit["study"] and x["used"] == int(unit["source_uses"])
                and x["assigned"] + x["controls"] == int(unit["evaluation_records"]), "Evidence units")
        require(x["matched"] == x["assigned"], "Missing control for a supplied note")
        require(x["eligible"] <= x["acquired"] and x["old_delivered"] <= 2 * x["acquired"],
                "Impossible enrollment")
        require(x["used"] <= x["eligible"] + x["reused"], "Untracked history")
        require(x["source_version"] == (40 if n == 41 else n), "Unexpected history source")
        if n == 41:
            require(x["reused"] == by_version[40]["used"] == x["used"]
                    and x["author"] == by_version[40]["author"], "Reuse link")
        else:
            require(x["reused"] == 0, "Unexpected reuse")
        expected = (27, 22, 1, 1) if n == 45 else (0, 0, 0, 0)
        require((x["failures"], x["recovered"], x["blocked"], x["unmatched"]) == expected,
                "Do not count blocked intents or missing decisions as physical attempts")
        if n == 2:
            check_transfer(x)
        else:
            check_native(x)
    require(data["shared"] == [[40, 41, by_version[41]["used"]]], "History overlap")
    require(sum(r["used"] - r["reused"] for r in records) == data["distinct_notes"], "Distinct notes")
    require(data["gemini_cross_study_shared_masked_inputs"] == 0, "Shared native input across studies")


def panels(records):
    groups = {
        "all": records,
        "cross_version": [r for r in records if r["author"] != r["reader"]],
        "same_version": [r for r in records if r["author"] == r["reader"]],
        "same_new_sources": [r for r in records if r["author"] == r["reader"] and not r["reused"]],
        "same_new_all_used_complete": [
            r for r in records if r["author"] == r["reader"] and not r["reused"]
            and r["used"] == r["acquired"] and not r["blocked"]
        ],
    }
    out = []
    for name, subset in groups.items():
        total = Counter()
        for r in subset:
            total.update({k: r[k] for k in NUMBERS})
        distinct = total["used"] - total["reused"]
        calls = total["author_calls"] + total["reader_calls"]
        out.append(dict(panel=name, studies=len(subset), source_uses=total["used"],
                        distinct_used=distinct, acquisitions=total["acquired"],
                        unused=total["acquired"] - distinct, episodes=total["assigned"] + total["controls"],
                        diagnostic=total["diagnostic"], assignments=total["assigned"], controls=total["controls"],
                        controls_without_note_pair=total["unmatched"], author_calls=total["author_calls"],
                        reader_calls=total["reader_calls"], completed=calls, sends=calls + total["failures"],
                        failed_sends=total["failures"], recovered_calls=total["recovered"],
                        blocked_before_send=total["blocked"]))
    return out


def products():
    data = read(DATA / "verified-counts.json")
    validate(data, rows(UNITS))
    fields = ("version", "study", "author", "reader", "source_version", "identity", "pairing", *NUMBERS)
    ordered = [{k: x[k] for k in fields} for x in data["studies"]]
    return {"roles.csv": encode(ordered), "panels.csv": encode(panels(ordered))}
