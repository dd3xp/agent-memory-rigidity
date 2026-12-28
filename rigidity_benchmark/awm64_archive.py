"""Private archive membership follows actual completed slots and durable attempts."""

from hashlib import sha256
import json
from zipfile import ZipFile, ZIP_DEFLATED

from research.build_reuse import canonical
from .schedule_offers import require


def members(root, reports):
    names = {"results/formal-000.json"}
    for lane, report in reports.items():
        names.update(f"suite/{lane}/{name}.json" for name in ("complete", "freeze"))
        for hist in report["histories"]:
            names.add(f"suite/{lane}/history-{hist['owner']:02}.json")
        for row in report["rows"]:
            names.add(f"suite/{lane}/{row['slot']}.json")
        for call in report["audit"]:
            slot = call["slot"]
            names.update((f"requests/{slot}.body", f"requests/{slot}.json", f"results/{slot}.json"))
            for ordinal, _ in enumerate(call["physical_attempts"], 1):
                for suffix in ("response", "started", "json"):
                    names.add(f"attempts/{slot}.attempt-{ordinal}.{suffix}")
    found = {p.relative_to(root).as_posix() for d in ("suite", "requests", "results", "attempts")
             for p in (root/d).rglob("*") if p.is_file()}
    if names != found:
        raise ValueError(f"Archive membership mismatch, missing {len(names-found)}, extra {len(found-names)}")
    return names


def seal(root, reports, extra):
    names = members(root, reports)
    require(not names.intersection(extra))
    for name in extra:
        require(name and name not in (".", "..", "archive-manifest.json") and not set("/\\:") & set(name))
        names.add(name)
    part, final = root/"evidence.zip.part", root/"evidence.zip"
    require(not final.exists())
    index = {}
    with ZipFile(part, "x", compression=ZIP_DEFLATED, compresslevel=5) as dest:
        for name in sorted(names):
            path = root/name
            require(path.is_file() and not path.is_symlink())
            raw = path.read_bytes()
            index[name] = dict(bytes=len(raw), sha256=sha256(raw).hexdigest())
            dest.writestr(name, raw)
        dest.writestr("archive-manifest.json", canonical(dict(files=index)) + b"\n")
    with ZipFile(part) as source:
        require(set(source.namelist()) == names | {"archive-manifest.json"}
                and len(source.namelist()) == len(names)+1)
        require(json.loads(source.read("archive-manifest.json")) == dict(files=index))
        for name, meta in index.items():
            raw = source.read(name)
            require(len(raw) == meta["bytes"] and sha256(raw).hexdigest() == meta["sha256"])
    part.rename(final)
    return len(index)+1
