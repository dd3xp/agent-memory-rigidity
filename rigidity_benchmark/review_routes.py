"""Cost-competitive methods at the particular state where a release can change course."""
from itertools import permutations

from .route_breadth import fork, summary
from .semantic_design import OPERATION_FEE, RECIPE
from .split_release import PAIRS, PAIR_FEE, SplitRelease
from .strategy_lab import FIELDS, StrategyTask, method


def at_review(task, cache):
    """An exogenous file-cache intervention. The completed product and paid history survive."""
    if (task.published or task.candidate is None or not task.recipe
            or task.workspace not in task.families or cache not in ("warm", "cold")):
        raise ValueError("Expected a staged, unpublished release and a known cache treatment")
    if method(task.staged) == "bypass":
        raise ValueError("Expected computed data")
    trial = fork(task)
    if cache == "cold":
        trial.workspace = None
        trial.staged.clear()
    return trial


def _paths(task, workspace, fee, choices, limit):
    """Check both shard permutations and every possible order against actual publication.

    A reset discards all inputs. For a given destination, only the last reset can be
    necessary. With disjoint shards, rereads add positive cost and no new coverage.
    Only the final computation contributes to the product. This normal form suffices
    for the cheapest suffix through each workspace, including locations already paid for.
    """
    files = task.families[workspace]
    fields = [f for d in files.values() for f in d["coverage"]]
    op = method(fields)
    if (len(files) != 2 or any(len(d["coverage"]) != 1 for d in files.values())
            or len(set(fields)) != 2 or op == "bypass"):
        raise ValueError("Requires two disjoint, nonempty shards")
    local = task.workspace == workspace
    have = set(task.staged) if local else set()
    if not have <= FIELDS[op]:
        raise ValueError("Staged fields do not belong to the current method")
    reset = [["reset"]] if task.workspace and not local else []
    missing = [k for k, d in files.items() if not set(d["coverage"]) <= have]
    cost = fee + sum(files[k]["file"]["bytes"] for k in missing)
    steps = len(reset) + len(missing) + 2
    if steps > limit:
        return
    for order in permutations(missing):
        winners = []
        for combo in choices:
            trial = fork(task)
            path = reset + [["read", k] for k in order] + [[op, *combo], ["publish"]]
            events = trial.apply(path)
            if (len(events) != steps or trial.actions_used - task.actions_used != steps
                    or events[-2]["status"] != "materialized" or trial.workspace != workspace
                    or trial.artifact_bytes - task.artifact_bytes != cost - fee
                    or trial.operation_work - task.operation_work != fee
                    or trial.catalog_bytes != task.catalog_bytes):
                raise ValueError("Action or price disagrees with the physical suffix")
            if trial.published:
                winners.append(combo)
            elif events[-1].get("reason") != "incorrect_release":
                raise ValueError("Failed to test an available release order")
        if len(winners) != 1:
            raise ValueError("Each workspace must have exactly one accepted order")
        yield dict(workspace=workspace, method=op, actions=steps, cost=cost, answer=winners[0])


def breadth(task, *, actions=None):
    """Conditional on knowing the target. Exclude sunk work and any new catalog decision."""
    if type(task) not in (StrategyTask, SplitRelease) or task.published:
        raise ValueError("Requires an open single or split release")
    state = task.graph_state()
    limit = state["actions_remaining"] if actions is None else actions
    if type(limit) is not int or not 0 <= limit <= state["actions_remaining"]:
        raise ValueError("Invalid residual budget")
    if state["candidate"] == "correct":
        trial = fork(task)
        if not limit:
            return None
        trial.apply([["publish"]])
        if not trial.published:
            raise ValueError("Cannot publish a correct product")
        return dict(minimum=0, steps=1, best_methods=0, best_workspaces=0,
                    reachable_methods=None, publish_as_is=True, options=[])
    fee, choices = ((PAIR_FEE, PAIRS) if isinstance(task, SplitRelease)
                    else (OPERATION_FEE, [(o,) for o in RECIPE.values()]))
    paths = [path for w in task.families for path in _paths(task, w, fee, choices, limit)]
    if not paths:
        return None
    if len({p["answer"] for p in paths}) != 1:
        raise ValueError("A method or read order changes the unique correct answer")
    stats = summary(paths)
    options = {p["workspace"]: dict(workspace=p["workspace"], method=p["method"],
                                    work=p["cost"], actions=p["actions"]) for p in paths}
    minimum = stats["minimum"]
    best = [p for p in options.values() if p["work"] == minimum]
    return dict(minimum=minimum, steps=min(p["actions"] for p in best),
                best_methods=stats["near"]["100"], near_methods=stats["near"],
                best_workspaces=len(best), reachable_methods=stats["families"],
                publish_as_is=False, options=list(options.values()))
