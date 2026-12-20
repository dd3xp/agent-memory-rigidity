"""Offline tests of voluntary inspection, edit localization and shared decision costs."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical
from .native_tools import SOURCE
from .persistence_design import MENU
from .review_routes import at_review
from .runner import Reply, save
from .semantic_design import CATALOG_FEE, RECIPE
from .split_control import process
from .split_forks import play
from .split_losses import score
from .split_release import ORDERS, PAIR_FEE, PAIRS, STREAMS, build
from .split_tools import INSPECT, LOOKUP, SKIP
from .strategy_lab import MINIMUM


def fixtures(root, block, panel, width, cache):
    """Development seeds only. The old release is constructed, never credited to an agent."""
    old = (ORDERS[block % 2],) * 2
    tasks = {}
    for i, target in enumerate(PAIRS):
        kind = "distinct" if panel == "shared" else panel
        task = build(root / str(i), 191400 + block, 194200 + block, kind, width, target)
        process(task, task.case["anchor"], old)
        tasks[target] = at_review(task, cache)
    return tasks


def scripted(content, policy):
    """Only information exposed in the tool request can affect these controls."""
    needs_edit = content["prepublication_check"] != "verified"
    if content["operation"] == LOOKUP:
        inspect = policy == "always" or (policy in ("selective", "inspect_both") and needs_edit)
        return (INSPECT if inspect else SKIP), {}
    commands = []
    if needs_edit and policy != "unchanged":
        state = content["state"]
        original = tuple(state["recipe"].split("|"))
        if policy in ("always", "selective"):
            current = content["current_catalog"]["current_view_contract"]
            desired = tuple(RECIPE[current[s]] for s in STREAMS)
        else:
            if policy == "inspect_both":
                policy = "both"
            if policy not in {"east", "west", "both"}:
                raise ValueError("Unknown blind policy")
            desired = tuple(ORDERS[1-ORDERS.index(o)] if policy in (s, "both") else o
                            for s, o in zip(STREAMS, original, strict=True))
        if desired != original:
            entries = content["available_workspaces"]
            if state["workspace"] is None:
                selected = entries[0]
                commands.extend("read "+k for k in selected["artifacts"])
            else:
                selected = next(e for e in entries if e["workspace"] == state["workspace"])
            commands.append(" ".join([selected["kind"], *desired]))
    return "execute", dict(actions=commands + ["publish"])


def fake_adapter(policy):
    """No endpoint, credentials or network. Feed local function calls through the Google decoder."""
    def adapter(req):
        name, args = scripted(req.content, policy)
        call = {"functionCall": dict(name=name, args=args)}
        data = dict(modelVersion=req.model, responseId="fixture-" + req.slot,
                    candidates=[dict(finishReason="STOP", content=dict(parts=[call]))])
        result = req.decode_response("google", canonical(data))
        if not result["native_tool"]["accepted"]:
            raise ValueError("Control generated an invalid native function")
        return Reply(req.model, result["status"], result["response"],
                     (dict(status="fixture", usage={}),), result["id"])
    return adapter


def _measure(report, policy, cache):
    queries = int(policy in ("always", "selective", "inspect_both"))
    edit_rule = "both" if policy == "inspect_both" else policy
    slots = 4 + 2*queries
    ledger = report["usage"][SOURCE]
    if (ledger["decisions"] != slots or ledger["physical_requests"] != slots or
            len({c["request_sha256"] for c in report["calls"]}) != slots):
        raise ValueError("Duplicated or missing fixture decision")
    counts = Counter(fixture_decisions=slots, logical_worlds=4, references=0, correct=0,
                     correct_local_change=0, correct_both_change=0, correct_stable=0,
                     extra_work=0, inspections=0, changed_work=0, stable_work=0)
    for row in report["rows"]:
        needed = row["required"]
        stable = needed == "neither"
        correct = stable or edit_rule in ("always", "selective", needed)
        lookup = policy == "always" or (queries and not stable)
        op = not stable and policy != "unchanged"
        price = PAIR_FEE if cache == "warm" else 2*MINIMUM
        expected = int(lookup)*CATALOG_FEE + int(op)*price
        if (row["delivered"] != bool(correct) or row["inspected"] != lookup or
                row["extra_work"] != expected or not row["submitted"] or
                row["materializations"] != int(op) or
                row["first_edit"] != ((needed if edit_rule in ("selective", "always") else edit_rule) if op else None) or
                row["extra_actions"] != 1 + int(lookup) + int(op)*(1 if cache == "warm" else 3)):
            raise ValueError("Wrong publication, charge or first edit")
        counts["references"] += len(row["slots"])
        counts["inspections"] += int(row["inspected"])
        counts["correct"] += int(row["delivered"])
        counts["extra_work"] += row["extra_work"]
        counts["stable_work" if stable else "changed_work"] += row["extra_work"]
        part = "stable" if stable else "both_change" if needed == "both" else "local_change"
        counts["correct_" + part] += int(row["delivered"])
    return counts


def audit(root):
    stats = defaultdict(Counter)
    decomposition = {}
    example = {}
    profiles = defaultdict(Counter)
    for b in range(8):
        for panel, width in MENU:
            base = fixtures(root / f"{b}-{panel}-{width}", b, panel, width, "warm")
            for cache in ("warm", "cold"):
                tasks = {k: at_review(t, cache) for k, t in base.items()}
                for policy in ("unchanged", "east", "west", "both", "inspect_both", "selective", "always"):
                    label = f"{cache}/{policy}"
                    key = f"{b}-{panel}-{width}-{cache}-{policy}"
                    run = play(tasks, fake_adapter(policy), prefix=key)
                    counts = _measure(run, policy, cache)
                    if b == 0 and panel == "distinct" and width == 4 and cache == "warm":
                        example[policy] = next(r for r in run["rows"] if r["required"] == "east")
                    for group, values in score(run).items():
                        decomposition.setdefault(label, {}).setdefault(group, Counter()).update(values)
                    stats[label].update(counts)
                    profiles[f"{label}/{panel}-{width}"].update(counts)
    return dict(model_calls=0, type="scripted_interface_control", sites=8*len(MENU),
                by_cache_policy=stats, by_menu=profiles, losses=decomposition, example_east=example)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        save(args.output, audit(Path(tmp)))
