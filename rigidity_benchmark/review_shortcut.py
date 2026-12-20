"""A no-model control for what a binary check can identify about processing."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from .competitive_episode import completion
from .review_design import STUDY, reconstruct, verdict
from .runner import save
from .semantic_design import RECIPE


def suffix(staged, signal):
    """Only these two inputs reach the policy. It never sees the contract or history."""
    choices = set(RECIPE.values())
    if len(choices) != 2 or staged not in choices or signal not in ("verified", "mismatch"):
        raise ValueError("Expected a binary task with a visible verdict")
    if signal == "verified":
        return [["publish"]]
    other, = choices - {staged}
    return [["materialize", other], ["publish"]]


def controls(sites):
    stats = defaultdict(Counter)
    cells = defaultdict(Counter)
    for task, _, _ in sites.values():
        signal = verdict(task)
        staged = task.recipe
        cells[staged][signal] += 1
        minimum = completion(task, 1)
        for name, observed in (("preserve", "verified"), ("flip", "mismatch"), ("verdict_only", signal)):
            trial = deepcopy(task)
            steps = suffix(staged, observed)
            trial.apply(steps)
            cost = trial.operation_work - task.operation_work
            if trial.actions_used - task.actions_used != len(steps):
                raise ValueError("Unexecuted suffix")
            exact = trial.published
            shortest = exact and minimum == dict(actions=len(steps), additional_work=cost)
            if name == "verdict_only" and not shortest:
                raise ValueError("The verdict alone did not suffice at this boundary")
            stats[name, signal].update(n=1, delivered=int(exact), shortest=int(shortest), work=cost)
    return dict(study=STUDY, model_calls=0, sites=len(sites), staged_by_verdict=dict(cells),
                # Descriptive in-sample ceiling with only the staged order and one fixed
                # suffix per order. The model also has access to a truthful catalog.
                staged_only_ceiling=sum(max(c.values()) for c in cells.values()),
                policies={name: {s: dict(stats[name, s]) for s in ("verified", "mismatch")}
                          for name in ("preserve", "flip", "verdict_only")})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("parent", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        save(args.output, controls(reconstruct(args.parent, Path(tmp) / "worlds")))
