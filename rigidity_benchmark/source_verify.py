"""Verify the public source experiment without the provider, private memory or an API key."""
from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from research.build_reuse import digest
from .runner import load, save
from .source_analysis import export
from .source_design import CALL_CAP, STUDY
from .source_history import analyze
from .source_qualification import reproduce
from .source_remedies import diagnose


def match(raw, sha, name):
    if digest(raw) != sha:
        raise ValueError(f"Content changed: {name}")


def inputs(source):
    manifest = load(source/"source-manifest.json")
    proof = load(source/"verification.json")
    if (manifest["study"] != STUDY or manifest["max_calls"] != CALL_CAP or proof["status"] != "passed"
            or proof["driver_exit"]["exit_code"] != 0
            or manifest["batch_sha256"] != proof["driver_exit"]["batch_sha256"]):
        raise ValueError("Unmatched execution or archive")
    archive = source/"executor-source.zip"
    match(archive.read_bytes(), manifest["source_sha256"], archive.name)
    with ZipFile(archive) as z:
        pins = manifest["source_pins"]
        expected = set(pins) | {"tests/__init__.py", "research/__init__.py"}
        if len(z.namelist()) != len(expected) or set(z.namelist()) != expected:
            raise ValueError("Unexpected source package")
        for name in expected:
            match(z.read(name), pins.get(name, digest(b"")), name)
    for name, key in (("graphs.json", "design"), ("cross-plan.json", "cross_plan"),
                      ("route-qualification.json", "qualification")):
        match((source/name).read_bytes(), manifest[key+"_sha256"], name)
    protocol = source.parents[1]/"protocols"/"source-intervention-v13.json"
    match(protocol.read_bytes(), manifest["protocol_sha256"], protocol.name)
    expected = load(source/"qualification.json")
    expected.pop("implementation")
    if reproduce(source) != expected:
        raise ValueError("Unexpected offline qualification")
    for name in ("result.json", "model-decisions.json", "tool-shapes.json"):
        match((source/name).read_bytes(), proof["public_projection_and_analysis"][name]["sha256"], name)
    ledger = load(source/"model-decisions.json")
    for record, call in zip(load(source/"tool-shapes.json"), ledger, strict=True):
        if (any(call[k] != record[k] for k in ("slot", "model", "status"))
                or record["attempt_sha256"] != call["physical_attempts"][-1]["receipt_sha256"]):
            raise ValueError("Tool and decision ledgers disagree")
    if (len(ledger) != proof["formal_decisions"]
            or sum(len(c["physical_attempts"]) for c in ledger) != proof["formal_physical"]):
        raise ValueError("Recorded spend differs")


def verify(source, *, figures=False):
    inputs(source)
    release = load(source/"reproduction.json")
    parent = source.parent/"release-v12-mirror"/"result.json"
    match(parent.read_bytes(), release["public_parent_sha256"], parent.name)
    names = ["analysis/summary.json", "analysis/assignments.json", "analysis/assignments.csv",
             "remedies.json", "history.json"]
    with TemporaryDirectory() as d:
        root = Path(d)
        summary = export(source, root/"analysis")
        remedies = diagnose(*(load(source/f) for f in ("result.json", "graphs.json", "cross-plan.json")))
        save(root/"remedies.json", remedies)
        save(root/"history.json", analyze(load(parent), load(root/"analysis/assignments.json")))
        if figures:
            from .source_figure import render
            render(root/"analysis", root/"figures")
            names.extend(["figures/sources.pdf", "figures/sources.png", "figures/manifest.json"])
        for name in names:
            raw = (root/name).read_bytes()
            if (source/name).read_bytes() != raw:
                raise ValueError(f"Reconstruction differs: {name}")
            match(raw, release["clean_reproduction"][name], name)
    return dict(study=STUDY, new_model_calls=0, reproduced=len(names), states=summary["eligible"],
                registered_effect=summary["primary"]["effect"], graph_witnesses=remedies["all_gated"]["verified"])


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--figures", action="store_true", help="Requires the original Matplotlib and font environment")
    args = parser.parse_args()
    print(verify(args.source, figures=args.figures))
