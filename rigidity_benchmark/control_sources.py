"""Read only the existing public, redacted studies. No private inputs or gateways."""
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import digest
from . import cross_model, matched_routes, native_tools
from .runner import load

STUDIES = (native_tools.STUDY, matched_routes.STUDY)


def verified(source, filename):
    v = load(source / "verification.json")
    file = source / filename
    proof = v["public_projection_and_analysis"][filename]
    if v["status"] != "passed" or digest(file.read_bytes()) != proof["sha256"]:
        raise ValueError("Unverified public input")
    return load(file)


@contextmanager
def environments(source):
    """Rebuild physical inputs in a temporary directory and bind to both frozen plans."""
    with TemporaryDirectory() as tmp:
        root = Path(tmp) / "data"
        if source.name == native_tools.STUDY:
            cross_model.prepare(root, study=source.name)
            graphs, plan = cross_model.open_design(root)
        elif source.name == matched_routes.STUDY:
            matched_routes.prepare(root)
            graphs, plan = matched_routes.open_design(root)
        else:
            raise ValueError("Expected a fixed v6 or v7 source")
        if graphs != verified(source, "graphs.json") or plan != verified(source, "cross-plan.json"):
            raise ValueError("Physical reconstruction differs")
        cases = {}
        for case in graphs["evaluation"]:
            layout = graphs["layouts"][case["layout"]]
            if "menu" in case:
                layout = matched_routes.resolve(layout, case)
            cases[case_key(case)] = layout, case
        if len(cases) != len(graphs["evaluation"]):
            raise ValueError("Ambiguous task identity")
        yield root, cases


def case_key(row):
    return row["cohort"], row["world"], row["openness"], row.get("menu", "original")
