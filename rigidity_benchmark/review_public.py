"""Public v18 replay from finite action codes and a ledger without response text."""
from argparse import ArgumentParser
from collections import Counter
from copy import deepcopy
import csv
from pathlib import Path
from tempfile import TemporaryDirectory

from .analysis import usage_summary
from .competitive_episode import completion
from .persistence_replay import project_ledger
from .persistence_trial import partial
from .repair_access_public import VOCABULARY, commitment, decode, encode
from .review_design import CALL_CAP, NOTES, REVIEWS, SOURCE, STUDY, make_plan, reconstruct
from .review_score import paired, replay, summary, totals
from .review_trial import key
from .runner import load, save
from .semantic_design import MAX_ACTIONS, RECIPE
from .typed_tools import dispatch


def project(plan, report, audit):
    ledger = project_ledger(audit)
    if report["study"] != STUDY or len(ledger) != CALL_CAP:
        raise ValueError("Incomplete ledger")
    records = []
    for spec, site in zip(plan["schedule"], report["sites"], strict=True):
        if spec["folder"] != site["folder"] or set(site["results"]) != {key(a) for a in spec["sequence"]}:
            raise ValueError("Different parent or arms")
        for item in spec["sequence"]:
            data = site["results"][key(item)]
            call = ledger[len(records)]
            if call["slot"] != item["slot"] or call["arm"] != key(item):
                raise ValueError("Misaligned charges")
            codes = encode(data["submitted"])
            records.append(dict(slot=item["slot"], codes=codes, proof=commitment(call, codes, data["edge"])))
    return dict(study=STUDY, vocabulary=[list(a) for a in VOCABULARY], records=records), ledger


def restore(site, item, record, call):
    parent, _, data = site
    task = deepcopy(parent)
    state = task.graph_state() | dict(slot=item["slot"], turn=3, catalog_known=True,
                                     trace_position=len(task.trail), minimum=completion(task, 1))
    state.update({k: call[k] for k in ("request_sha256", "content_sha256", "payload_sha256")})
    codes = record["codes"]
    answer = decode(codes)
    if answer is None:
        stop = "invalid_response" if call["status"] == "completed" else "model_"+call["status"]
    else:
        state["tool_feedback"] = dispatch(task, answer)
        stop = "published" if task.published else (
            "action_budget" if task.actions_used >= MAX_ACTIONS else "decision_budget")
    edge = partial(task, state, stop, data["result"])
    if record != dict(slot=item["slot"], codes=codes, proof=commitment(call, codes, edge)):
        raise ValueError("Changed decisions, observations or usage")
    return dict(edge=edge, submitted=answer)


def reconstruct_rows(sites, plan, public, ledger):
    if (set(public) != {"study", "vocabulary", "records"} or public["study"] != STUDY
            or public["vocabulary"] != [list(v) for v in VOCABULARY] or plan != make_plan(sites)
            or len(public["records"]) != CALL_CAP or len(ledger) != CALL_CAP):
        raise ValueError("Unexpected projection, assignment or ledger")
    restored = []
    for i, spec in enumerate(plan["schedule"]):
        name = spec["folder"]
        arms = {key(item): restore(sites[name], item, public["records"][4*i+j], ledger[4*i+j])
                for j, item in enumerate(spec["sequence"])}
        restored.append(dict(folder=name, results=arms))
    report = dict(study=STUDY, sites=restored)
    return replay(sites, plan, report, ledger), report


def path_type(events, order, wrong, delivered):
    first = next((e for e in events if e["status"] == "materialized"), None)
    if not first:
        return "published_as_is" if delivered else "failed_no_operation"
    if first["action"][1] == order:
        return "corrected" if wrong and delivered else "recomputed" if delivered else "right_but_failed"
    return "wrong_then_delivered" if delivered else "wrong_then_failed"


def decisions(sites, plan, restored, rows):
    for spec, site, row in zip(plan["schedule"], restored["sites"], rows, strict=True):
        task = sites[row["folder"]][0]
        truth = RECIPE[task.case["contract"]]
        wrong = row["candidate"] == "wrong"
        for pos, item in enumerate(spec["sequence"], 1):
            arm = key(item)
            outcome = site["results"][arm]["edge"]["result"]
            events = outcome["trace"]
            metrics = row[arm]
            first = next((e for e in events if e["status"] == "materialized"), None)
            workspace = first["state"]["workspace"] if first else ""
            method, order = first["action"] if first else ("", "")
            path = path_type(events, truth, wrong, outcome["exact"])
            if (metrics["corrected_and_delivered"] != int(path == "corrected")
                    or metrics["first_correct"] != (truth == order)
                    or metrics["wrong_first"]+metrics["first_correct"]+metrics["no_operation"] != 1
                    or metrics["actions"] != len(events)
                    or metrics["work"] != outcome["charged_work"]-sites[row["folder"]][2]["result"]["charged_work"]):
                raise ValueError("Inconsistent classification")
            yield dict(slot=item["slot"], folder=row["folder"], block=row["block"], panel=row["panel"],
                       level=row["level"], contract=row["current"], learned=row["learned"], candidate=row["candidate"],
                       prior_submission=row["originally_submitted"], position=pos, note=item["note"], review=item["review"],
                       initial_workspace=task.workspace, initial_order=task.recipe, first_workspace=workspace,
                       first_method=method, first_order=order, path=path, **metrics)


def strata(rows, paths, ledger):
    wrong = [r for r in rows if r["candidate"] == "wrong"]
    groups = {}
    for var in ("block", "current", "level", "panel", "originally_submitted"):
        for k in sorted({r[var] for r in wrong}):
            sample = [r for r in wrong if r[var] == k]
            groups[f"{var}/{k}"] = dict(n=len(sample), counts=totals(sample))
    stable = [r for r in rows if r["current"] == r["learned"]]
    correct = [r for r in rows if r["candidate"] == "correct"]
    for key_, sample in (("stable", stable), ("changed_correct", [r for r in correct if r not in stable])):
        groups[key_] = dict(n=len(sample), counts=totals(sample))
    # Sensitivity to inherited histories. Eight deletion estimates are not eight independent tests.
    sensitivity = {}
    for block in sorted({r["block"] for r in wrong}):
        sample = [r for r in wrong if r["block"] != block]
        net = paired(sample, "keep", "corrected_and_delivered")["net"]
        sensitivity[str(block)] = dict(remaining=len(sample), net=net)
    profiles = {}
    for candidate in ("wrong", "correct"):
        for n in NOTES:
            for v in REVIEWS:
                seq = [p for p in paths if (p["candidate"], p["note"], p["review"]) == (candidate, n, v)]
                slots = {p["slot"] for p in seq}
                calls = [call for call in ledger if call["slot"] in slots]
                u = usage_summary(calls)[SOURCE]
                if len(seq) != len(calls) or len(seq) != len(slots):
                    raise ValueError("Unmatched cost")
                profiles[f"{candidate}/{n}/{v}"] = dict(
                    paths=dict(Counter(p["path"] for p in seq)), usage=u,
                    work=sum(p["work"] for p in seq), failed_work=sum(p["work"] for p in seq if not p["delivery"]))
    return dict(groups=groups, leave_one_history_out=sensitivity, profiles=profiles, total_usage=usage_summary(ledger))


def derive(parent, source, output):
    plan = load(source/"plan.json")
    public = load(source/"decisions.json")
    ledger = load(source/"model-decisions.json")
    with TemporaryDirectory() as tmp:
        sites = reconstruct(parent, Path(tmp)/"worlds")
        rows, restored = reconstruct_rows(sites, plan, public, ledger)
        paths = list(decisions(sites, plan, restored, rows))
    save(output/"scores.json", summary(rows))
    save(output/"assignments.json", rows)
    save(output/"strata.json", strata(rows, paths, ledger))
    with (output/"decisions.csv").open("x", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(paths[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(paths)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("parent", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    derive(args.parent, args.source, args.output)
