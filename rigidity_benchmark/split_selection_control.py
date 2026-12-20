"""A scripted reversal under equal inspection rates. Runs without a model or transport."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from .persistence_design import MENU
from .runner import save
from .semantic_design import RECIPE
from .split_audit import fake_adapter, fixtures
from .split_losses import paired
from .split_selection import ALL, ARMS, CHANGES, LOCAL, STABLE, contrast, cross, schedule
from .split_tools import LOOKUP

# Each row sets the lookup policy, the response to visible information and the blind guess.
# Only the lookup policy reads whether the note is present. These are not learner outcomes.
RULES = (
    ("both", "follow", "unchanged"),
    ("facts", "follow", "unchanged"),
    ("facts", "east_trigger", "unchanged"),
    ("note", "follow", "east"),
    ("note", "follow", "east"),
    ("neither", "follow", "unchanged"),
)


def policy(index):
    lookup, informed, blind = RULES[index]

    def respond(req):
        c = req.content
        if c["operation"] == LOOKUP:
            arm = "note" if "saved_experience" in c else "facts"
            mode = "selective" if lookup in (arm, "both") else "unchanged"
        elif c["current_catalog"] is None:
            mode = blind
        else:
            contract = c["current_catalog"]["current_view_contract"]
            east_is_old = RECIPE[contract["east"]] == c["state"]["recipe"].split("|")[0]
            mode = "unchanged" if informed == "east_trigger" and east_is_old else "selective"
        return fake_adapter(mode)(req)

    return respond


def projection_sizes(site):
    """Costs of taking different projections of ONE shared ledger, not extra trials."""
    optional = set()
    checked = set()
    for report in site["optional"].values():
        optional.update(c["slot"] for c in report["calls"])
        checked.update(row["required"] for row in report["rows"] if row["inspected"])

    def slots(keys):
        return {site["fixed"][a][k]["slots"][0] for a in ARMS for k in keys}

    fixed = slots(ALL)
    if optional | fixed != {c["slot"] for c in site["calls"]} or len(fixed) != 8:
        raise ValueError("Missing or duplicated decision")
    return dict(optional=len(optional), fixed_only=len(fixed),
                optional_plus_either=len(optional | slots(checked)),
                optional_plus_local=len(optional | slots(LOCAL)),
                optional_plus_all=len(optional | fixed), shared=len(optional & fixed))


def summary(sites):
    return dict(local=contrast(sites), changes=contrast(sites, CHANGES),
                stable=contrast(sites, (STABLE,)))


def audit(root):
    histories, costs, by_menu, ledger = [], Counter(), {}, set()
    for i in range(len(RULES)):
        name = f"H{i+1}"
        for j, (panel, width) in enumerate(MENU):
            label = f"{panel}-{width}"
            prefix = f"{name}-{label}"
            tasks = fixtures(root / prefix, i, panel, width, "warm")
            reverse = (i + j) % 2
            plan = schedule(ALL)
            site = cross(tasks, policy(i), prefix=prefix,
                         facts=[{"synthetic_history": name}], note=f"fixture-{name}",
                         order=plan[::-1] if reverse else plan,
                         optional_order=ARMS[::-1] if reverse else ARMS)
            slots = {c["slot"] for c in site["calls"]}
            if slots & ledger or len(slots) != len(site["calls"]):
                raise ValueError("Reused a decision across sites")
            ledger.update(slots)
            costs.update(projection_sizes(site))
            histories.append(dict(history=name, **site["optional"]))
            by_menu.setdefault(label, []).append(site)
    check = paired(histories)
    profiles = [summary(sites) for sites in by_menu.values()]
    if (any(s != profiles[0] for s in profiles) or len(ledger) != costs["optional_plus_all"]
            or check["local_note_minus_facts"] != -len(MENU)):
        raise ValueError("The deterministic selection example drifted")
    return dict(type="synthetic_selection_counterexample", model_calls=0,
                histories=check["history_count"], menus=list(by_menu),
                rules=[dict(inspect=i, informed=p, blind=b) for i, p, b in RULES],
                per_menu=profiles[0], all_sites=summary([s for v in by_menu.values() for s in v]),
                fixture_decisions=costs)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        save(args.output, audit(Path(tmp)))
