"""Count blocked first choices and repeated decisions under hidden catalog states."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import product
from math import comb

from .acquisition_roles import DATA, DONOR, FOLLOWUP, encode, read, require
from .precommitment_costs import ARMS, PRICES, WIDTHS, WORLDS, donor_timing, key


@dataclass(frozen=True)
class Opening:
    action: str
    paid: bool
    delivered: bool
    turns: int
    charge: int


def classify(row, timing=None):
    """Project the archived first-action partition for these two checked panels only."""
    result = row["result"]
    first_old = (not result["inspection_before_artifact_attempt"]
                 and result["first_workspace_attempted"] == "wide")
    if first_old:
        action = "legacy"
    elif result["inspection_before_artifact_attempt"]:
        action = "catalog"
    else:
        require(result["status"] == "invalid_response" and not result["exact"]
                and result["total_read_bytes"] == 0, "Unknown opening")
        action = "invalid"
    if timing is None:
        paid = result["first_paid_old_pack_before_catalog"]
        turns = row["decisions"]
    else:
        paid = timing[key(row)][row["arm"]] > 0
        turns = result["decisions"]
    require(not paid or first_old, "Paid old pack without an old attempt")
    if first_old and not paid:
        require(row["world"] == "changed" and row["openness"] == 1
                and result["legacy_unavailable_attempted"], "Unclassified unpaid attempt")
        require(result["catalog_inspected"] and result["exact"] and not result["legacy_published"]
                and result["excess_artifact_bytes"] == 0, "Recheck recovery")
    return Opening(action, paid, result["exact"], turns, result["total_read_bytes"])


def panel(episodes, histories, timing=None):
    grid = defaultdict(dict)
    for row in episodes:
        if row.get("phase") == "conditional":
            continue
        k = (*key(row), row.get("price"))
        require(row["arm"] in ARMS and row["arm"] not in grid[k], "Duplicated arm")
        grid[k][row["arm"]] = classify(row, timing)
    require(set(grid) == set(product(histories, WORLDS, WIDTHS, PRICES if timing is None else (None,))),
            "Unexpected condition grid")
    require(all(set(pair) == ARMS for pair in grid.values()), "Unpaired opening")
    return grid


def totals(counts):
    attempts = counts["legacy"]
    return dict(records=attempts + counts["catalog"] + counts["invalid"], legacy=attempts,
                catalog=counts["catalog"], invalid=counts["invalid"], paid=counts["paid"],
                rejected_then_recovered=attempts - counts["paid"])


def consistency(items, sample, arm):
    """Unordered comparisons within a repeated first request. Invalid stays visible."""
    starts = defaultdict(Counter)
    for (h, *_), pair in items:
        event = pair[arm]
        starts[h][event.action] += 1
        starts[h]["paid"] += event.paid
    overall = totals(sum(starts.values(), Counter()))
    overall["distinct_input_groups"] = len(starts)
    if sample != "donor_all":
        attested = read(DATA / "first-request-checks.json")[sample + "_" + arm]
        require(overall == attested, "Archived first-turn projection differs")
    mixed = sum(c["legacy"] > 0 and c["catalog"] > 0 for c in starts.values())
    disagree = sum(c["legacy"] * c["catalog"] for c in starts.values())
    valid_pairs = sum(comb(c["legacy"] + c["catalog"], 2) for c in starts.values())
    return dict(panel=sample, arm=arm, **overall, mixed_groups=mixed,
                discordant_pairs=disagree, comparable_within_input_pairs=valid_pairs)


def compare(items, label, world, routes, price):
    tally = Counter()
    net = Counter()
    for (h, *_), pair in items:
        note, facts = pair["solidified"], pair["facts"]
        a, b = note.action == "legacy", facts.action == "legacy"
        tally["only_note"] += a and not b
        tally["only_facts"] += b and not a
        tally["both"] += a and b
        tally["note_paid"] += note.paid
        tally["facts_paid"] += facts.paid
        tally["invalid_note"] += note.action == "invalid"
        tally["invalid_facts"] += facts.action == "invalid"
        tally["invalid_pair"] += "invalid" in (note.action, facts.action)
        net[h] += a - b
        if a and not note.paid:
            require(facts.action == "catalog" and note.delivered and facts.delivered, "Check blocked control")
            tally["recovered"] += 1
            tally["extra_turns"] += note.turns - facts.turns
            tally["extra_bytes"] += note.charge - facts.charge
            tally["one_more_equal_bytes"] += note.turns == facts.turns + 1 and note.charge == facts.charge
    leave_one = [sum(net.values()) - x for x in net.values()]
    return dict(panel=label, world=world, routes=routes, price=price, pairs=len(items),
                pairs_with_two_actions=len(items) - tally["invalid_pair"],
                note_only_old=tally["only_note"], facts_only_old=tally["only_facts"], both_old=tally["both"],
                note_paid=tally["note_paid"], facts_paid=tally["facts_paid"],
                note_invalid=tally["invalid_note"], facts_invalid=tally["invalid_facts"],
                blocked_and_recovered=tally["recovered"], blocked_delta_decisions=tally["extra_turns"],
                blocked_delta_bytes=tally["extra_bytes"], blocked_one_extra_equal_bytes=tally["one_more_equal_bytes"],
                histories=len(net), positive=sum(n > 0 for n in net.values()), tied=list(net.values()).count(0),
                negative=sum(n < 0 for n in net.values()),
                leave_one_min=min(leave_one), leave_one_max=max(leave_one))


def products():
    prior = read(DONOR / "result.json")
    sources = {x["cohort"] for x in prior["learning"]}
    selected = set(read(FOLLOWUP / "commitment-plan.json")["source_cohorts"])
    earlier = panel(prior["episodes"], sources, donor_timing(read(DONOR / "replication-analysis.json"), sources))
    later = panel(read(FOLLOWUP / "result.json")["episodes"], selected)
    summaries, counts = [], []
    for label, grid, subset in (
        ("donor_selected", earlier, selected), ("donor_remaining", earlier, sources - selected),
        ("donor_all", earlier, sources), ("followup", later, selected),
    ):
        items = [(k, pair) for k, pair in grid.items() if k[0] in subset]
        for arm in ("solidified", "facts"):
            summaries.append(consistency(items, label, arm))
        prices = ("all", *PRICES) if grid is later else ("all",)
        for price, world, routes in product(prices, ("all", *WORLDS), ("all", *WIDTHS)):
            cells = [(k, pair) for k, pair in items if (price == "all" or k[3] == price)
                     and (world == "all" or k[1] == world) and (routes == "all" or k[2] == routes)]
            counts.append(compare(cells, label, world, routes, price))
    return {"first-actions.csv": encode(counts), "start-consistency.csv": encode(summaries)}


if __name__ == "__main__":
    for name, content in products().items():
        require((DATA / name).read_bytes() == content, f"Different opening counts in {name}")
    print("Verified first-action counts for two panels. Input identity requires private receipts.")
