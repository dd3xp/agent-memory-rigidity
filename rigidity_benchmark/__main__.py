"""Prepare and run Memory Rigidity Benchmark release-v1."""

from argparse import ArgumentParser
from importlib import import_module
from pathlib import Path
import json

from .analysis import public_report
from .environment import SEED
from .receipts import Archive
from .runner import READER, WRITER, ProceduralMemory, load, oracle, prepare, run, save


def component(specification):
    module, name = specification.split(":", 1)
    return getattr(import_module(module), name)()


def main():
    cli = ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="command", required=True)
    create = sub.add_parser("prepare")
    create.add_argument("directory", type=Path)
    create.add_argument("--seed", type=int, default=SEED)
    demo = sub.add_parser("dry-run")
    demo.add_argument("directory", type=Path)
    demo.add_argument("--seed", type=int, default=SEED)
    trial = sub.add_parser("run")
    trial.add_argument("directory", type=Path)
    trial.add_argument("--adapter", required=True, help="Module:factory producing a model adapter")
    trial.add_argument("--memory", help="Module:factory producing a memory policy")
    trial.add_argument("--workers", type=int, default=1)
    verify = sub.add_parser("verify")
    verify.add_argument("directory", type=Path)
    verify.add_argument("--receipts", type=Path, required=True)
    verify.add_argument("--against", type=Path, required=True)
    verify.add_argument("--memory", help="Module:factory producing the original memory policy")
    for command in (trial, verify):
        command.add_argument("--author", default=WRITER)
        command.add_argument("--reader", default=READER)
    args = cli.parse_args()
    root = args.directory.resolve()
    if args.command in ("prepare", "dry-run"):
        design = prepare(root, args.seed)
        if args.command == "prepare":
            print(json.dumps({"protocol": design["protocol"], "learning_tasks": len(design["training"]),
                              "evaluation_pairs": len(design["evaluation"]), "model_calls": 0}))
            return
    if args.command == "verify":
        archive = Archive(args.receipts.resolve())
        memory = component(args.memory) if args.memory else ProceduralMemory()
        report, audit = run(root, archive, memory=memory, author=args.author, reader=args.reader)
        archive.complete()
        if public_report(report, audit) != load(args.against):
            raise ValueError("The archived original requests do not reproduce this result")
        print(json.dumps({"verified": True, "evaluation_tasks": report["evaluation_tasks"],
                          "original_physical_requests": report["physical_model_requests"], "new_model_calls": 0}))
        return
    if (root / "report.json").exists() or (root / "decision-audit.json").exists():
        raise FileExistsError("This run already has a report or decision ledger")
    dry = args.command == "dry-run"
    adapter = oracle if dry else component(args.adapter)
    memory = ProceduralMemory() if dry or not args.memory else component(args.memory)
    report, audit = run(root, adapter, memory=memory, workers=1 if dry else args.workers, scripted=dry,
                        author=WRITER if dry else args.author, reader=READER if dry else args.reader)
    save(root / "decision-audit.json", audit)
    save(root / "report.json", report)
    save(root / "summary.json", public_report(report, audit))
    print(json.dumps({"mode": report["mode"], "evaluation_tasks": report["evaluation_tasks"],
                      "exact": sum(row["result"]["exact"] for row in report["rows"]),
                      "model_calls": report["physical_model_requests"]}))


if __name__ == "__main__":
    main()
