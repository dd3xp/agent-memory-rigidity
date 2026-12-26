"""Check the sources behind the fixed 13-study inventory and a separate v47 appendix.

Archive-only findings are attestations. The public checks bind them to task
schedules and releases, without publishing notes, replies or assignment keys.
"""
from collections import Counter, defaultdict
from itertools import combinations

from . import acquisition_roles as ac
from . import claim_review, paired_readers
from .acquisition_roles import encode, read, release, require, rows

DATA = ac.DATA.parent / "model-transfer"
INDEX = ac.DATA.parent / "opposed-workflows" / "endpoints.csv"
EXTRA = (10, 34, 35, 36, 47)
GEMINI = "gemini-3.5-flash-lite"


def check_rejection(root):
    summary = read(root / "analysis" / "summary.json")
    attempts = rows(root / "analysis" / "assignments.csv")
    eligible = [x for x in attempts if x["gate"] == "eligible"]
    require(len(attempts) == 128 and len(eligible) == 28 and all(
        x["world"] == "changed" and x["memory_available"] == "True" for x in eligible),
        "Only observed, correctable rejections are paired")
    require(len({x["cohort"] for x in eligible}) == summary["accepted_notes"] == 16,
            "Exposed authors in v10")
    branches = Counter()
    for e in read(root / "result.json")["episodes"]:
        require(e["source_model"] == e["reader_model"] == GEMINI, "Repair model")
        branches["prefix"] += len(e["gate"]["prefix_calls"])
        gate = e["gate"]["gate"]
        suffix = set(e["continuations"])
        if gate == "eligible":
            require(suffix == {"facts", "procedure"}, "Missing eligible continuation")
            branches["pairs"] += 1
        else:
            require(suffix <= {"facts"}, "Unexpected treatment before eligibility")
            branches["other"] += len(suffix)
    require(branches == {"prefix": 253, "other": 39, "pairs": len(eligible)}, "Suffix accounting")
    return len(eligible), len(eligible), branches["prefix"] + branches["other"], 16


def bank_counts(n, root):
    plan = read(root / "plan.json")
    report = read(root / "verification.json")
    require(plan["model"] == report["model"] == GEMINI, "Bank model")
    if n in (35, 36):
        require(plan["history_source"] == release(34).name and report["prior_authors"] == 16
                and report["new_learning_calls"] == 0, "Imported history")
    observations = rows(root / "analysis" / "decisions.csv")
    require(sum(len(t["sequence"]) for t in plan["schedule"]) == len(observations),
            "Scheduled exposures")
    bundles = defaultdict(list)
    writers = set()
    for r in observations:
        bundles[r["scene"], r.get("mode")].append(r["view"])
        require((r["view"] == "fixed_history") == (not r["source"]), "Author of control")
        if r["source"]:
            writers.add(r["source"])
    expected = Counter(["fixed_history", "matched", "east", "west"])
    require(all(Counter(x) == expected for x in bundles.values()), "Each control is shared")
    require(3*len(bundles) == report["verified_note_deliveries"], "Exposed workflows")
    if n == 35:
        require({m for _, m in bundles} == {"empty", "full", "masked"}
                and Counter(k for k, _ in bundles) == Counter({k: 3 for k, _ in bundles}),
                "Same scenes across three display conditions")
        require(report["original_driver_exit_code"] == report["exit_code"] == 1
                and report["recovery"]["exit_code"] == report["recovery"]["model_calls"] == 0
                and report["recovery"]["unmodified_result"],
                "Preserve the original packaging failure")
    return 3*len(bundles), len(bundles), 0, len(writers)


def check_extra(row):
    n = row["version"]
    root = release(n)
    source = 34 if n in (35, 36) else n
    require(row["source"] == source and row["model"] == GEMINI, "Wrong source or reader")
    require(all(type(v) is int and v >= 0 for k, v in row.items() if k != "model"), "Count type")
    if n == 47:
        data = read(root / "counts.json")
        info = data["enrollment"]
        require(read(root / "plan.json")["model"] == GEMINI and info["deliveries_0_1_2"] == [0, 1, 31],
                "Openness acquisition")
        require(info["valid_writes"] == info["attempted"] == info["admitted"] == 32, "Writers")
        require({(x["changed"], x["width"]) for x in data["cells"]} ==
                {(b, w) for b in (False, True) for w in (1, 2, 8, 16)}, "Width and price cells")
        pairs = sum(x["n"] for x in data["cells"])
        require(pairs == info["matched_pairs"] == 256 and 2*pairs == info["evaluations"], "Openness pairs")
        counts = pairs, pairs, 0, info["admitted"]
        authorship = 3*info["attempted"]
    else:
        calls = read(root / "model-decisions.json")
        proof = read(root / "verification.json")
        field = "verified_native_model_and_high_requests" if n == 10 else "identity_verified"
        require(proof[field] == len(calls) and all(c["model"] == GEMINI
                and c["status"] == "completed" for c in calls), "Native model check")
        counts = check_rejection(root) if n == 10 else bank_counts(n, root)
        authorship = sum(c["phase"] != "evaluation" for c in calls) if n == 10 else (48 if n == 34 else 0)
        require(len(calls) == authorship + row["evaluation"], "Completed records")
    require(counts == (row["assigned"], row["controls"], row["unpaired"], row["used"]),
            "Arms, untargeted decisions, and histories")
    require(row["written"] == (row["used"] if source == n else 0)
            and row["authorship"] == authorship and row["masked_unique"] == row["controls"],
            "Author acquisition or masked comparison")
    require(row["evaluation"] == sum(counts[:3]), "Evaluation decisions")


def study_rows(archive):
    prior = read(ac.DATA / "verified-counts.json")
    ac.validate(prior, rows(ac.UNITS))
    main = {}
    for x in prior["studies"]:
        n = x["version"]
        main[n] = dict(version=n, source=x["source_version"], author=x["author"], reader=x["reader"],
                       used=x["used"], author_decisions=x["author_calls"], reader_decisions=x["reader_calls"],
                       with_workflow=x["assigned"], comparators=x["controls"], unpaired=x["unmatched"],
                       diagnostic=x["diagnostic"])
    require(tuple(x["version"] for x in archive["added"]) == EXTRA, "Incomplete supplementary audit")
    for x in archive["added"]:
        check_extra(x)
        n = x["version"]
        main[n] = dict(version=n, source=x["source"], author=x["model"], reader=x["model"],
                       used=x["used"], author_decisions=x["authorship"], reader_decisions=x["evaluation"],
                       with_workflow=x["assigned"], comparators=x["controls"], unpaired=0, diagnostic=0)
    for n, x in main.items():
        # v10 uses fresh final decisions following a common prefix. Earlier
        # decisions and unpaired suffixes are not experimental comparisons.
        x["background_decisions"] = 292 if n == 10 else 0
        x["scope"] = "supplement" if n == 47 else "index"
        x["new_used"] = x["used"] if x["source"] == n else 0
        x["reader_change"] = int(x["author"] != x["reader"])
        owner = main[x["source"]]
        require(owner["author"] == x["author"] and owner["new_used"] == x["used"], "Shared cohort")
    shared = [[a, b, main[a]["used"]] for a, b in combinations(sorted(main), 2)
              if main[a]["source"] == main[b]["source"]]
    require(shared == archive["shared"], "Unexpected shared texts")
    require(sum(x["new_used"] for n, x in main.items() if n != 47) == archive["index_distinct"]
            and sum(x["new_used"] for x in main.values()) == archive["all_distinct"], "Union mismatch")
    require(sum(x["author_decisions"] + x["reader_decisions"] for x in main.values())
            == archive["unique_receipts"] and archive["native_masked_cross"] == 0, "Identity audit")
    return main


def map_outcomes(main):
    actual = claim_review.endpoints()
    require(encode(actual) == INDEX.read_bytes(), "Original outcome drift")
    counts = Counter(int(x["version"]) for x in actual)
    require(set(counts) == set(main) - {47} and [n for n in counts if counts[n] > 1] == [35],
            "Supplemental rows must stay outside fixed inventory")
    out = []
    for x in actual:
        n = int(x["version"])
        origin = main[n]
        out.append(dict(version=n, outcome=x["endpoint"], status=x["status"], source=origin["source"],
                        author=origin["author"], reader=origin["reader"], unit=x["assignment_unit"],
                        candidates=x["candidate_units"], observed=x["included_units"],
                        positions=x["positions"], estimate=x["estimate"]))
    return out


def products():
    main = study_rows(read(DATA / "archive-counts.json"))
    return {"histories.csv": encode([main[i] for i in sorted(main)]),
            "outcomes.csv": encode(map_outcomes(main)), "paired-readers.csv": paired_readers.products(),
            "price-switch.csv": paired_readers.price_switch(),
            "overlap-support.csv": paired_readers.price_support()}


if __name__ == "__main__":
    for name, data in products().items():
        require(data == (DATA / name).read_bytes(), name)
    print("Verified the fixed inventory, separate supplement and dual-reader summaries.")
