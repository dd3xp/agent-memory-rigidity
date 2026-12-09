"""Run the stable/changed release grid with an optional physical catalog read."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from gzip import GzipFile, decompress
from io import BytesIO
from itertools import product
from pathlib import Path
from random import Random
import json

from research import build_reuse as build

from . import VERSION
from .catalog_analysis import measures, public_report
from .environment import ARMS, COHORTS, MAX_ACTIONS, MAX_TURNS, OPENNESS, RULES, SHAPES, TRAINING_TASKS, WORLD_STATES, Task
from .receipts import Archive
from .runner import (
    READER, WRITER, ProceduralMemory, Reply, execute_episode, learn, load, open_design,
    oracle, prepare as prepare_release, save,
)

PROTOCOL = "release-v2-optional-catalog"
CATALOG_FEE = 768
MAX_CALLS = COHORTS * len(OPENNESS) * len(WORLD_STATES) * len(ARMS) * MAX_TURNS
INSPECT = ["inspect_catalog"]
OPTIONAL_RULES = RULES | {
    "inspect_catalog": f"The current catalog is available on request. Use {json.dumps(INSPECT)} as the only action in a batch "
                       f"to read it for {CATALOG_FEE} bytes and receive current workspaces, exact artifact names, "
                       "coverage and byte prices. Direct artifact reads are allowed without it.",
    "observations": "Historical observations describe earlier releases. The results of your own actions describe this "
                    "release. After a read you can use the returned current coverage and missing components.",
    "reply": 'Return JSON such as {"actions":[["inspect_catalog"]]} or {"actions":[["read","workspace/file"],["publish"]]}.',
}


class OptionalCatalogTask(Task):
    def __init__(self, layout, case, packet):
        self.packet = packet
        super().__init__(layout, case)

    def starting_catalog(self):
        return None, 0

    def observation(self):
        return super().observation() | {"catalog_read_bytes": self.catalog_bytes}

    def apply(self, actions):
        if actions != [INSPECT] or self.actions_used >= MAX_ACTIONS or self.published_sha256 is not None:
            return super().apply(actions)
        self.actions_used += 1
        if self.catalog is not None:
            return [self.record(INSPECT, "rejected", detail="catalog_already_read")]
        self.catalog = read_catalog_packet(build.ROOT, self.packet, self.case)
        self.catalog_bytes = self.packet["bytes"]
        event = self.record(INSPECT, "catalog_inspected")
        event["catalog_read_bytes"] = self.catalog_bytes
        event["packet_sha256"] = self.packet["sha256"]
        return [event]

    def result(self, terminal):
        base = super().result(terminal)
        first_read = next((step for step in self.trail if isinstance(step["action"], list)
                           and len(step["action"]) == 2 and step["action"][0] == "read"), None)
        attempted = first_read["action"][1] if first_read else ""
        first_workspace = attempted.split("/", 1)[0] if isinstance(attempted, str) else ""
        inspection = next((index for index, step in enumerate(self.trail)
                           if step["status"] == "catalog_inspected"), None)
        read_index = next((index for index, step in enumerate(self.trail) if step is first_read), None)
        return base | {
            "catalog_fee_bytes": self.packet["bytes"],
            "catalog_inspected": inspection is not None,
            "inspection_before_artifact_attempt": inspection is not None and (read_index is None or inspection < read_index),
            "first_workspace_attempted": first_workspace if first_workspace in SHAPES else None,
            "total_read_bytes": base["artifact_bytes"] + base["catalog_bytes"],
        }


def read_catalog_packet(root, packet, case):
    raw = (root / packet["path"]).read_bytes()
    if len(raw) != CATALOG_FEE or packet["bytes"] != CATALOG_FEE or build.digest(raw) != packet["sha256"]:
        raise ValueError("The fixed-price catalog packet changed")
    catalog = decompress(raw)
    if build.digest(catalog) != case["catalog"]["sha256"]:
        raise ValueError("The optional catalog differs from the original current catalog")
    return json.loads(catalog)


def episode_key(case):
    return f"{case['layout']}-{case['world']}-{case['openness']}"


def catalog_packets(root, design, *, directory_name="optional-catalogs"):
    directory = root / directory_name
    directory.mkdir()
    packets = {}
    for case in design["evaluation"]:
        catalog = (root / case["catalog"]["path"]).read_bytes()
        if build.digest(catalog) != case["catalog"]["sha256"]:
            raise ValueError("The original catalog hash changed")
        buffer = BytesIO()
        with GzipFile(fileobj=buffer, mode="wb", filename="", mtime=0) as stream:
            stream.write(catalog)
        compressed = buffer.getvalue()
        if len(compressed) > CATALOG_FEE:
            raise ValueError("A catalog exceeds the common physical price")
        data = compressed.ljust(CATALOG_FEE, bytes(1))
        name = episode_key(case)
        path = directory / f"{name}.gz"
        with path.open("xb") as output:
            output.write(data)
        packet = {"path": path.relative_to(root).as_posix(), "bytes": len(data), "sha256": build.digest(data)}
        read_catalog_packet(root, packet, case)
        packets[name] = packet
    return packets


def pack_source(root, design, histories, *, scripted):
    sources = [{
        "cohort": history["cohort"], "facts": history["facts"], "memory": history["memory"],
        "facts_sha256": build.digest(build.canonical(history["facts"])),
        "memory_sha256": build.digest(build.canonical(history["memory"])),
        "archived_physical_requests": sum(len(call["physical_attempts"]) for call in history["audit"]),
    } for history in histories]
    return {
        "author": WRITER, "seed": design["seed"], "source_protocol": VERSION,
        "design_sha256": build.digest((root / "design.json").read_bytes()), "histories": sources,
        "mode": "scripted" if scripted else "model",
    }


def source_histories(root, design, adapter, source_result=None):
    histories = []
    for cohort in range(1, design["cohorts"] + 1):
        cases = [case for case in design["training"] if case["cohort"] == cohort]
        history = learn(cohort, cases, design, WRITER, adapter, ProceduralMemory())
        outcomes = history["outcomes"]
        if (len(outcomes) != TRAINING_TASKS or not isinstance(history["memory"], str)
                or not all(row["exact"] and row["memory_write_accepted"] for row in outcomes)
                or not outcomes[-1]["received_previous_memory"]):
            raise ValueError("An original history needs two verified releases and accepted model writes")
        facts_sha = build.digest(build.canonical(history["facts"]))
        memory_sha = build.digest(build.canonical(history["memory"]))
        if source_result:
            expected = next(item for item in source_result["training"] if item["cohort"] == cohort)
            historical_hashes = {e["historical_facts_sha256"] for e in source_result["episodes"] if e["cohort"] == cohort}
            if memory_sha != expected["frozen_memory_sha256"] or historical_hashes != {facts_sha}:
                raise ValueError("The replayed learning outcomes differ from the published original history")
        histories.append(history)
    return pack_source(root, design, histories, scripted=source_result is None)


def freeze_source(root, receipts, against):
    """Reconstruct only the old learning calls. The release branches stay unused."""
    design = open_design(root)
    result = load(against)
    if (result["protocol"], result["author"], result["mode"], result["design_sha256"]) != (
            VERSION, WRITER, "model", build.digest((root / "design.json").read_bytes())):
        raise ValueError("Supply the published and independently verified release-v1 result")
    archive = Archive(receipts)
    source = source_histories(root, design, archive, result)
    return source | {"published_result_sha256": build.digest(against.read_bytes())}


def evaluation_decision_cap(design):
    return len(design["evaluation"]) * len(ARMS) * MAX_TURNS


def install_catalog_study(root, design, source, *, packets=None):
    if (source["design_sha256"] != build.digest((root / "design.json").read_bytes())
            or source["author"] != WRITER
            or [h["cohort"] for h in source["histories"]] != list(range(1, design["cohorts"] + 1))):
        raise ValueError("The design and source history assignments must match")
    save(root / "source-history.json", source)
    manifest = {
        "protocol": PROTOCOL, "fee_bytes": CATALOG_FEE, "maximum_decisions": evaluation_decision_cap(design),
        "design_sha256": source["design_sha256"],
        "source_sha256": build.digest((root / "source-history.json").read_bytes()),
        "packets": catalog_packets(root, design) if packets is None else packets,
    }
    save(root / "catalog-study.json", manifest)
    return manifest


def prepare(root, source):
    return install_catalog_study(root, prepare_release(root, source["seed"], cohorts=len(source["histories"])), source)


def open_study(root, scripted):
    design = open_design(root)
    raw = (root / "source-history.json").read_bytes()
    source, manifest = json.loads(raw), load(root / "catalog-study.json")
    if (manifest["protocol"], manifest["fee_bytes"], manifest["maximum_decisions"], manifest["design_sha256"],
        manifest["source_sha256"], source["mode"]) != (
            PROTOCOL, CATALOG_FEE, evaluation_decision_cap(design), build.digest((root / "design.json").read_bytes()),
            build.digest(raw), "scripted" if scripted else "model"):
        raise ValueError("The optional-catalog study differs from the qualified protocol")
    if source["design_sha256"] != manifest["design_sha256"]:
        raise ValueError("The frozen historical design differs")
    for history in source["histories"]:
        if (build.digest(build.canonical(history["facts"])), build.digest(build.canonical(history["memory"]))) != (
                history["facts_sha256"], history["memory_sha256"]):
            raise ValueError("A frozen original checkpoint or factual history changed")
    if set(manifest["packets"]) != {episode_key(case) for case in design["evaluation"]}:
        raise ValueError("A held-out task lacks its corresponding catalog packet")
    return design, source, manifest


def run(root, adapter, *, workers=1, reader=READER, scripted=False, first_slot=1):
    design, source, manifest = open_study(root, scripted)
    trained = {history["cohort"]: history for history in source["histories"]}
    cases = list(product(design["evaluation"], ARMS))
    Random(design["seed"] + 97).shuffle(cases)

    def evaluate(entry):
        index, (case, arm) = entry
        history = trained[case["cohort"]]
        recall = history["memory"] if arm == "solidified" else None
        packet = manifest["packets"][episode_key(case)]
        task = OptionalCatalogTask(design["layouts"][case["layout"]], case, packet)
        result, audit = execute_episode(task, history["facts"], recall, OPTIONAL_RULES, reader,
                                        index * MAX_TURNS + first_slot, adapter)
        for call in audit:
            call.update(arm=arm, cohort=case["cohort"], world=case["world"], openness=case["openness"])
        return {
            "layout": case["layout"], "cohort": case["cohort"], "world": case["world"],
            "openness": case["openness"], "arm": arm, "memory_exposed": recall is not None,
            "historical_facts_sha256": history["facts_sha256"], "catalog_sha256": case["catalog"]["sha256"],
            "catalog_packet_sha256": packet["sha256"], "result": result | {"decisions": len(audit)},
        }, audit

    with ThreadPoolExecutor(max_workers=workers) as pool:
        outputs = list(pool.map(evaluate, enumerate(cases)))
    rows = sorted((row for row, _ in outputs), key=lambda row: (row["cohort"], row["openness"], row["world"], row["arm"]))
    calls = sorted((call for _, audit in outputs for call in audit), key=lambda call: call["slot"])
    ids = [call["response_id"] for call in calls if call["response_id"]]
    physical = sum(len(call["physical_attempts"]) for call in calls)
    if len({call["slot"] for call in calls}) != len(calls) or len(calls) > manifest["maximum_decisions"] or len(ids) != len(set(ids)):
        raise ValueError("A benchmark slot or original provider response was reused")
    if scripted and physical:
        raise ValueError("The zero-model witness contains physical attempts")
    cells, paired = measures(rows, calls, cohorts=design["cohorts"])
    return {
        "protocol": PROTOCOL, "seed": design["seed"], "cohorts": len(trained),
        "author": source["author"], "reader": reader, "memory_adapter": ProceduralMemory.name,
        "mode": source["mode"], "source_release_result_sha256": source.get("published_result_sha256"),
        "design_sha256": manifest["design_sha256"], "source_history_sha256": manifest["source_sha256"],
        "catalog_manifest_sha256": build.digest((root / "catalog-study.json").read_bytes()),
        "catalog_fee_bytes": CATALOG_FEE, "training_tasks_reused": len(design["training"]), "training_tasks_new": 0,
        "archived_learning_requests": sum(h["archived_physical_requests"] for h in trained.values()),
        "evaluation_tasks": len(rows), "nominal_request_cap": manifest["maximum_decisions"],
        "decision_calls": len(calls), "physical_model_requests": physical,
        "source_checkpoints": [{key: history[key] for key in ("cohort", "facts_sha256", "memory_sha256")}
                               for history in source["histories"]],
        "rows": rows, "paired": paired, "summary": cells,
    }, calls


def inspect_then_choose(request):
    if "current_catalog" not in request.content:
        return Reply(request.model, "completed", json.dumps({"actions": [INSPECT]}))
    return oracle(request)


def main():
    from .__main__ import component

    cli = ArgumentParser(description=__doc__)
    subs = cli.add_subparsers(dest="command", required=True)
    freeze = subs.add_parser("freeze-source")
    freeze.add_argument("root", type=Path)
    freeze.add_argument("--receipts", type=Path, required=True)
    freeze.add_argument("--against", type=Path, required=True)
    freeze.add_argument("--output", type=Path, required=True)
    create = subs.add_parser("prepare")
    create.add_argument("root", type=Path)
    create.add_argument("--source", type=Path, required=True)
    dry = subs.add_parser("dry-run")
    dry.add_argument("root", type=Path)
    live = subs.add_parser("run")
    live.add_argument("root", type=Path)
    live.add_argument("--adapter", required=True)
    live.add_argument("--workers", type=int, default=1)
    verify = subs.add_parser("verify")
    verify.add_argument("root", type=Path)
    verify.add_argument("--receipts", type=Path, required=True)
    verify.add_argument("--against", type=Path, required=True)
    args = cli.parse_args()
    root = args.root.resolve()
    if args.command == "freeze-source":
        save(args.output, freeze_source(root, args.receipts, args.against))
        return
    if args.command == "prepare":
        prepare(root, load(args.source))
        return
    scripted = args.command == "dry-run"
    if scripted:
        design = prepare_release(root)
        install_catalog_study(root, design, source_histories(root, design, oracle))
    elif args.command == "verify":
        archive = Archive(args.receipts)
        report, audit = run(root, archive)
        archive.complete()
        if load(args.against) != public_report(report, audit):
            raise ValueError("The original receipts do not reproduce the optional-catalog result")
        print(json.dumps({"verified": True, "new_model_calls": 0, "original_requests": report["physical_model_requests"]}))
        return
    if (root / "report.json").exists() or (root / "decision-audit.json").exists():
        raise FileExistsError("This optional-catalog run already has a report or decision ledger")
    adapter = inspect_then_choose if scripted else component(args.adapter)
    report, audit = run(root, adapter, workers=1 if scripted else args.workers, scripted=scripted)
    save(root / "decision-audit.json", audit)
    save(root / "report.json", report)
    save(root / "summary.json", public_report(report, audit))
    print(json.dumps({"mode": report["mode"], "evaluation_tasks": report["evaluation_tasks"],
                      "exact": sum(row["result"]["exact"] for row in report["rows"]),
                      "model_calls": report["physical_model_requests"]}))


if __name__ == "__main__":
    main()
