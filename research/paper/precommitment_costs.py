"""Offline cost decomposition of the source panel and its commitment follow-up."""
from collections import Counter, defaultdict
from itertools import product

from .acquisition_roles import DATA, DONOR, FOLLOWUP, encode, products as roles, read, require

ARMS = {"solidified", "facts"}
WIDTHS = (1, 2, 4, 8)
WORLDS = ("stable", "changed")
PRICES = ("original", "low_upfront")


def key(row):
    return row["cohort"], row["world"], row["openness"]


def donor_timing(analysis, cohorts):
    timing = {}
    for pair in analysis["pairs"]:
        k = key(pair)
        require(k not in timing and pair["observed_pair"] and pair["workflow_exposed"], "Bad donor pair")
        require(set(pair["behavior"]) == ARMS, "Incomplete timing")
        timing[k] = {}
        for arm, obs in pair["behavior"].items():
            old = obs["precommitment"]
            require(old is (obs["legacy_bytes_before_catalog"] > 0), "Donor paid-read flag differs")
            timing[k][arm] = obs["legacy_bytes_before_catalog"]
    require(set(timing) == set(product(cohorts, WORLDS, WIDTHS)), "Missing donor grid")
    return timing


def observation(row, timing):
    """The evidence attests equivalence of both event definitions on these data only."""
    y = row["result"]
    require(row["memory_exposed"] is (row["arm"] == "solidified"), "Exposure mismatch")
    if timing is not None:
        old = timing[key(row)][row["arm"]] > 0
    else:
        old = y["first_paid_old_pack_before_catalog"]
        require(old is (y["legacy_bytes_before_catalog"] > 0), "First read differs from any old read")
    require(y["total_read_bytes"] == y["artifact_bytes"] + y["catalog_bytes"], "Read charge discrepancy")
    require(type(y["exact"]) is bool, "Missing outcome")
    return dict(old=old, delivered=y["exact"], artifacts=y["artifact_bytes"], catalog=y["catalog_bytes"])


def pair_grid(episodes, cohorts, timing=None):
    entries = defaultdict(dict)
    for row in episodes:
        k, arm = key(row), row["arm"]
        require(arm in ARMS and arm not in entries[k], "Duplicate or unexpected cell")
        entries[k][arm] = observation(row, timing)
    require(set(entries) == set(product(cohorts, WORLDS, WIDTHS)), "Grid incomplete")
    require(all(set(v) == ARMS for v in entries.values()), "Missing comparison")
    return entries


def split_sources(grid, keep, label):
    by_source = Counter({k: 0 for k in keep})
    note = facts = 0
    for (h, _, _), obs in grid.items():
        if h in keep:
            a, b = obs["solidified"]["old"], obs["facts"]["old"]
            note += a
            facts += b
            by_source[h] += a - b
    values = list(by_source.values())
    return dict(sample=label, histories=len(keep), pairs=8 * len(keep), workflow_first=note, facts_first=facts,
                positive=sum(x > 0 for x in values), tied=values.count(0), negative=sum(x < 0 for x in values))


def summarize(pairs, panel, world, width):
    """Keep all deliveries. Only compare charges on pairs with two exact outputs."""
    s = Counter()
    sources = set()
    early_sources = set()
    for (h, _, _), pair in pairs:
        a, b = pair["solidified"], pair["facts"]
        sources.add(h)
        s["pairs"] += 1
        both = a["delivered"] and b["delivered"]
        s["joint"] += both
        s["only_workflow_delivers"] += a["delivered"] and not b["delivered"]
        s["only_facts_delivers"] += b["delivered"] and not a["delivered"]
        s["neither_delivers"] += not a["delivered"] and not b["delivered"]
        early = a["old"] and not b["old"]
        if early:
            early_sources.add(h)
        s["only_workflow_early"] += early
        s["only_facts_early"] += b["old"] and not a["old"]
        s["both_early"] += a["old"] and b["old"]
        if not both:
            s["early_not_joint"] += early
            continue
        artifacts = a["artifacts"] - b["artifacts"]
        catalog = a["catalog"] - b["catalog"]
        gap = artifacts + catalog
        s["artifact_delta"] += artifacts
        s["catalog_delta"] += catalog
        s["total_delta"] += gap
        if early:
            s["early_extra"] += gap > 0
            s["early_equal"] += gap == 0
            s["early_saved"] += gap < 0
            s["early_delta"] += gap
        else:
            s["other_unequal"] += gap != 0
    require(s["only_workflow_early"] == sum(s[k] for k in (
        "early_extra", "early_equal", "early_saved", "early_not_joint")), "Early-read counts")
    require(s["pairs"] == sum(s[k] for k in (
        "joint", "only_workflow_delivers", "only_facts_delivers", "neither_delivers")), "Pair coverage")
    columns = (
        "pairs", "joint", "only_workflow_delivers", "only_facts_delivers", "neither_delivers",
        "only_workflow_early", "only_facts_early", "both_early", "early_not_joint",
        "early_extra", "early_equal", "early_saved", "artifact_delta", "catalog_delta",
        "total_delta", "early_delta", "other_unequal",
    )
    return dict(panel=panel, world=world, legal_routes=width, histories=len(sources),
                histories_workflow_early_only=len(early_sources), **{k: s[k] for k in columns})


def stratify(panel, grid):
    for world in ("all", *WORLDS):
        for width in ("all", "open", *WIDTHS):
            pairs = [(k, v) for k, v in grid.items()
                     if (world == "all" or k[1] == world)
                     and (width == "all" or (width == "open" and k[2] > 1) or k[2] == width)]
            yield summarize(pairs, panel, world, width)


def changed_open(rows):
    return [x for x in rows if x["world"] == "changed" and x["openness"] > 1]


def switch(row):
    y = row["result"]
    changed = y["at_inspection"]["did_reset_after_catalog"]
    require(y["exact"] and changed != y["legacy_published"], "Check the final route after reset")
    return changed


def decision_points(episodes, conditional, panel, timing=None):
    """Distinguish paying before discovery from refusing a known cheaper alternative."""
    obs = {(key(x), x["arm"]): x["result"] for x in changed_open(episodes)}
    diagnostics = {(key(x), x["arm"]): x for x in changed_open(conditional)}
    require(len(diagnostics) == len(conditional), "Unpaired or repeated diagnostics")
    counts = Counter()
    for (k, arm), y in obs.items():
        if arm != "solidified":
            continue
        baseline = obs[k, "facts"]
        if timing is not None:
            paid = timing[k][arm] and not timing[k]["facts"]
        else:
            paid = y["first_paid_old_pack_before_catalog"] and not baseline["first_paid_old_pack_before_catalog"]
        if not paid:
            continue
        require(y["exact"] and baseline["exact"] and y["legacy_published"], "Natural route differs")
        counts["early"] += 1
        if not y["catalog_inspected"]:
            continue
        counts["inspection"] += 1
        # The archived paid prefix is not refunded by a reset.
        if timing is None:
            staged = y["legacy_bytes_before_catalog"]
        else:
            staged = timing[k][arm]
        gap = y["artifact_bytes"] - staged - y["minimum_artifact_bytes"]
        if timing is None:
            state = y["at_inspection"]
            require(gap == state["remaining_gap_keep_minus_restart"] and not state["did_reset_after_catalog"],
                    "Remaining cost must exclude the sunk payment")
        counts["gap"] += gap
        counts["strict_cheaper"] += gap > 0
        if (k, arm) in diagnostics:
            repeated, control = diagnostics[k, arm], diagnostics[k, "facts"]
            require(repeated["result"]["at_inspection"]["remaining_gap_keep_minus_restart"] == gap
                    == control["result"]["at_inspection"]["remaining_gap_keep_minus_restart"], "State differs")
            require(gap == 776, "Check each identical-input remaining payment")
            counts["identical_input"] += 1
            counts["repeated_switch"] += switch(repeated)
            counts["facts_switch"] += switch(control)
            counts["both_switched"] += switch(repeated) and switch(control)
    evidence = read(DATA / "verified-counts.json")["fork"][panel]
    # The raw third request and alternative-route checks are private attestations.
    require(evidence["visible_cost"] == counts["inspection"], "Unconfirmed receipt")
    fields = {"early", "inspection", "strict_cheaper", "gap", "identical_input",
              "repeated_switch", "facts_switch", "both_switched"}
    require(set(evidence) == fields | {"visible_cost"} and all(counts[k] == evidence[k] for k in fields),
            "Fork totals differ")
    full = Counter((switch(row), switch(diagnostics[k, "facts"]))
                   for (k, arm), row in diagnostics.items() if arm == "solidified")
    require(2 * sum(full.values()) == len(conditional), "Incomplete diagnostic arms")
    return dict(panel=panel, changed_open_pairs=len(obs) // 2, workflow_only_early=counts["early"],
                no_inspection=counts["early"] - counts["inspection"], inspected=counts["inspection"],
                cheaper_restart=counts["strict_cheaper"],
                keep_minus_restart_sum=counts["gap"] if counts["inspection"] else "",
                identical_workflow_inputs=counts["identical_input"], repeat_switch=counts["repeated_switch"],
                matched_facts_switch=counts["facts_switch"], diagnostic_pairs=sum(full.values()),
                workflow_only_switch=full[True, False], facts_only_switch=full[False, True],
                both_switch=full[True, True], neither_switch=full[False, False])


def costs():
    donor = read(DONOR / "result.json")
    past = read(DONOR / "replication-analysis.json")
    followup = read(FOLLOWUP / "result.json")
    plan = read(FOLLOWUP / "commitment-plan.json")
    selected = set(plan["source_cohorts"])
    pool = {x["cohort"] for x in donor["learning"]}
    require(len(selected) == 4 and len(pool) == 8 and selected < pool, "Wrong donor selection")
    require(donor["reader"] == followup["reader"] and donor["catalog_fee_bytes"] == followup["catalog_fee_bytes"],
            "Reader or inspection fee differs")
    timing = donor_timing(past, pool)
    prior = pair_grid(donor["episodes"], pool, timing)
    selection = [split_sources(prior, ids, label) for ids, label in (
        (selected, "selected"), (pool - selected, "remaining"), (pool, "all_donors"))]
    grids = {"prior_selected": {k: v for k, v in prior.items() if k[0] in selected},
             "prior_remaining": {k: v for k, v in prior.items() if k[0] not in selected}}
    main = [x for x in followup["episodes"] if x["phase"] == "principal"]
    require(len(main) == plan["principal_limit"] and {x["price"] for x in main} == set(PRICES),
            "Check diagnostic exclusion")
    forks = [decision_points(donor["episodes"], [], "donor", timing)]
    for price in PRICES:
        part = [x for x in main if x["price"] == price]
        grids[price] = pair_grid(part, selected)
        conditional = [x for x in followup["episodes"] if x["price"] == price and x["phase"] == "conditional"]
        forks.append(decision_points(part, conditional, price))
    attestation = read(DATA / "verified-counts.json")["prior_trace_consistency"]
    for stage, names in (("donor", ("prior_selected", "prior_remaining")), ("new", PRICES)):
        entries = [r for name in names for pair in grids[name].values() for r in pair.values()]
        require(attestation[stage] == dict(episodes=len(entries), old_first=sum(x["old"] for x in entries)),
                "Archived event cross-check differs")
    records = [r for name, grid in grids.items() for r in stratify(name, grid)]
    return {"selection.csv": encode(selection), "reads.csv": encode(records), "decision-points.csv": encode(forks)}


def products():
    return {**roles(), **costs()}


def verify():
    output = products()
    for name, content in output.items():
        require((DATA / name).read_bytes() == content, f"Public aggregate differs: {name}")


if __name__ == "__main__":
    verify()
    print("Verified release counts and five tables. Private provenance remains an attestation.")
