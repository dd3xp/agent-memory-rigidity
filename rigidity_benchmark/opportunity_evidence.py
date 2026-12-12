"""Bind public cost graphs to the catalogs hashed before the real trial."""

from base64 import b64encode, b64decode
from gzip import GzipFile, decompress
from io import BytesIO
from pathlib import Path

from research import build_reuse as build

from . import catalog_study as optional
from .opportunity_design import key
from .runner import load


def catalog_bytes(document):
    buffer = BytesIO()
    with GzipFile(fileobj=buffer, mode="wb", filename="", mtime=0) as stream:
        stream.write(build.canonical(document))
    compressed = buffer.getvalue()
    if len(compressed) > optional.CATALOG_FEE:
        raise ValueError("Catalog exceeds its qualified charge")
    return compressed.ljust(optional.CATALOG_FEE, bytes(1))


def export_graphs(root):
    plan, design = load(root/"opportunity-plan.json"), load(root/"design.json")
    items, packets = {}, {}
    for case in design["evaluation"]:
        document = optional.read_catalog_packet(root, plan["packets"][key(case)], case)
        if build.digest(catalog_bytes(document)) != plan["packets"][key(case)]["sha256"]:
            raise ValueError("Public graph does not reproduce the precommitted catalog")
        items[key(case)] = document
        packets[key(case)] = b64encode((root / plan["packets"][key(case)]["path"]).read_bytes()).decode("ascii")
    return {"study":plan["study"],"opportunity_plan_sha256":build.digest((root/"opportunity-plan.json").read_bytes()),
            "design_sha256":plan["design_sha256"],"catalogs":items,"packet_base64":packets}


def graph_for(plan, graphs, name):
    document=graphs["catalogs"][name]
    packet=plan["packets"][name]
    raw=b64decode(graphs["packet_base64"][name]) if "packet_base64" in graphs else catalog_bytes(document)
    if (build.digest(raw)!=packet["sha256"] or len(raw)!=packet["bytes"]
            or packet["bytes"]!=optional.CATALOG_FEE or decompress(raw)!=build.canonical(document)):
        raise ValueError("Published graph prices or edges changed after commitment")
    families={}
    for route in document["verified_workspaces"]:
        name=route["workspace"]
        if name in families:
            raise ValueError("Repeated workspace")
        families[name]={f["artifact"]:{"covers":f["covers"],"file":{"bytes":f["bytes"]}}
                        for f in route["artifacts"]}
        covered=[part for f in route["artifacts"] for part in f["covers"]]
        if sorted(covered)!=sorted(build.PARTS):
            raise ValueError("Workspace is not an exact partition")
    return {"families":families},{"active":sorted(families)}
