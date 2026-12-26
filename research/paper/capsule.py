"""Build a compact, deterministic supplement from the public tables cited by the paper."""
from argparse import ArgumentParser
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from .rebuild import ROOT, paper_text, read_table, reconstruct, replication_table, require, tariff_table


HERE = Path(__file__).resolve().parent
DOCUMENT = """# Reproducing the outcome tables

Extract this bundle and run the following from the extracted directory with Python 3.11 or newer.

    python -I -B verify.py

The check needs only Python's standard library. It verifies the included files against their
manifest, reconstructs the per-study counts and conditional tests, then compares the read-cost and price
tables to the manuscript excerpts. A mismatch stops execution.

The pricing pilot also includes its public feasible-plan grid and the masked-invoice calculation.
The check enumerates compatible invoice totals and old-choice counts and compares the reconstructed
sets with the stored sets. Feasible alternatives in this calculation are mathematical witnesses.

The builder uses LF for text, including when a local checkout converts line breaks to CRLF.
Verification of the extracted files is byte-exact.

The input files contain deidentified intermediate observations and summaries. The tests use
published actions, scores or episode records. The price experiment uses four aggregate rows. Those rows allow a repeat of the sign test
and arithmetic but no reconstruction of individual submissions. The masked-field analysis uses published sets
of compatible scores. When present, replication checks also reconcile the four group totals against
the two ledgers at four widths, the matched outcome categories and the old-choice counts. The archive does not contain the authors' original notes, model responses,
credentials or request bodies. It cannot verify delivery of those private notes, regenerate
model decisions or independently validate the raw source of each published observation.

An interrupted study is reported under its own key. Its completion bounds preserve the original
denominator. Hypothetical tails concern tables with filled cells and cannot stand in for a test
on the observed data. No missing answer is converted to a failed submission.

Different comparisons have different references. Read each result under its own key in
research/paper/evidence-index.json. Do not pool their numerators or their p-values.
"""

CHECK = '''"""Run offline in the extracted supplement."""
import hashlib
import json
from pathlib import Path
import runpy
import sys

root = Path(__file__).resolve().parent
manifest = json.loads((root/"files.json").read_bytes())
for name, expected in manifest.items():
    file = (root/name).resolve()
    if not file.is_relative_to(root) or hashlib.sha256(file.read_bytes()).hexdigest() != expected:
        raise ValueError("Incorrect file " + name)

def offline(event, args):
    if event.startswith("socket."):
        raise RuntimeError("No network required")

sys.addaudithook(offline)
sys.argv = ["rebuild.py"]
runpy.run_path(str(root/"research/paper/rebuild.py"), run_name="__main__")
if (root/"research/paper/price_visibility.py").is_file():
    sys.path.insert(0, str(root))
    sys.argv = ["price_visibility.py"]
    runpy.run_module("research.paper.price_visibility", run_name="__main__")
'''


def safe_path(name):
    entry = PurePosixPath(name)
    if (entry.is_absolute() or ".." in entry.parts or entry.as_posix() != name
            or not re.fullmatch(r"[a-zA-Z0-9_./-]+", name)
            or entry.suffix not in (".csv", ".json") or entry.parts[0].startswith(".")):
        raise ValueError("Expected an intermediate public result")
    return entry


def files():
    index = HERE/"evidence-index.json"
    contents = json.loads(index.read_bytes())
    expected = reconstruct(include_priced="prices" in contents["results"],
                           include_replication="replication" in contents["results"],
                           include_interrupted="interrupted" in contents["results"])
    require(contents == expected, "Index changed")
    table = read_table(contents["results"])
    article = (HERE/"manuscript.md").read_text(encoding="utf-8")
    require(article.count(table) == 1, "Excerpt is missing from the working paper")
    payload = {"research/paper/rebuild.py": paper_text(HERE/"rebuild.py"),
               "research/paper/evidence-index.json": paper_text(index),
               "research/paper/manuscript.md": ("# Read-cost table excerpt\n\n| Changed environment | 1 | 2 | 4 | 8 |\n"
                                               "| --- | ---: | ---: | ---: | ---: |\n"+table+"\n").encode(),
               "README.md": DOCUMENT.encode(), "verify.py": CHECK.encode()}
    if "prices" in contents["results"]:
        from .price_visibility import derive

        controls = ROOT/"identification-controls"
        sets = controls/"price-visibility/sets.json"
        require(derive() == json.loads(sets.read_bytes()), "Invoice identification sets changed")
        payload["research/__init__.py"] = b""
        payload["research/paper/__init__.py"] = b""
        payload["research/paper/price_visibility.py"] = paper_text(HERE/"price_visibility.py")
        for path in (sets, controls/"price-reversal/control.json"):
            payload["research/benchmark-results/"+path.relative_to(ROOT).as_posix()] = paper_text(path)
        tariffs = tariff_table(contents["results"])
        require(article.count(tariffs) == 1, "Missing price table")
        payload["research/paper/manuscript.md"] += (
            "\n# Price table excerpt\n\n"
            "| Prices | Options | Pairs | Note delivered / best | Off delivered / best | Joint | Total gap |\n"
            "| --- | --- | ---: | ---: | ---: | ---: | ---: |\n" + tariffs + "\n").encode()
    if "replication" in contents["results"]:
        replication = replication_table(contents["results"])
        require(article.count(replication) == 1, "Missing replication comparison")
        payload["research/paper/manuscript.md"] += (
            "\n# Independent replication\n\n"
            "| Study | Pairs | Note only | Off only | Tied | Exact p | Joint | Gap |\n"
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |\n"+replication+"\n").encode()
    if "interrupted" in contents["results"]:
        from .stopped_prices import manuscript_table

        stopped = manuscript_table(contents["results"]["interrupted"])
        require(article.count(stopped) == 1, "Missing interrupted comparison")
        for name in ("partial_pairs.py", "stopped_prices.py"):
            payload["research/paper/"+name] = paper_text(HERE/name)
        payload["research/paper/manuscript.md"] += (
            "\n# Fixed-cap stop, incomplete follow-up\n\n"
            "| Prices | Options | Paired | Note deliveries | Off deliveries | Joint | Gap |\n"
            "| --- | --- | ---: | ---: | ---: | ---: | ---: |\n"+stopped+"\n").encode()
    for name, digest in expected["inputs"].items():
        p = (ROOT/safe_path(name)).resolve(strict=True)
        require(p.is_relative_to(ROOT.resolve()), "Unrelated data")
        data = paper_text(p)
        require(hashlib.sha256(data).hexdigest() == digest, "Source changed")
        payload["research/benchmark-results/"+name] = data
    pins = {k: hashlib.sha256(v).hexdigest() for k, v in payload.items()}
    payload["files.json"] = (json.dumps(pins, indent=2, sort_keys=True)+"\n").encode()
    return payload


def bundle():
    buffer = io.BytesIO()
    with ZipFile(buffer, "w") as archive:
        for key, value in sorted(files().items()):
            info = ZipInfo(key, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, value, compress_type=ZIP_DEFLATED, compresslevel=9)
    return buffer.getvalue()


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    archive_path = parser.parse_args().output
    data = bundle()
    with archive_path.open("xb") as stream:
        stream.write(data)
    print("SHA256", hashlib.sha256(data).hexdigest())
