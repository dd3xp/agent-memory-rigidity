"""Build a deterministic, aggregate-only numerical review kit. No Git or network required."""

import argparse
import hashlib
import io
import re
import zipfile
from pathlib import Path

from .evidence_units import require

BASE = Path(__file__).resolve().parents[2]
PAPER = Path("research/paper")
BR = Path("research/benchmark-results")
CHECKS = BR / "identification-controls"
MODULES = ("aggregate_review", "exchange_counts", "exchange_tables", "evidence_units",
           "menu_sensitivity", "partial_pairs", "price_ladders", "ladder_counts")
TESTS = ("evidence_units", "price_ladders", "partial_pairs")
RENAME = {
    "release-v44-priced-rollup": "series-a",
    "release-v45-price-replication": "series-b",
    "release-v46-history-exchange": "series-c",
}
# Explicitly named inputs only. No directory walks, request records or paper source.
TABLES = {
    PAPER / "author-data": ("effects.csv", "partial.csv"),
    CHECKS / "menu-switches": ("sensitivity.csv",),
    CHECKS / "evidence-units": ("block-counts.json", "support.json", "units.csv",
                                "delivery.csv", "reuse.csv"),
    CHECKS / "price-ladders": ("anonymous-panels.json", "environment.json",
                               "conditions.csv", "transitions.csv", "uncertainty.json"),
    BR / "release-v44-priced-rollup": ("opportunities.csv", "outcomes.csv"),
    BR / "release-v45-price-replication": ("stopped-groups.json", "execution-counts.csv"),
    BR / "release-v46-history-exchange": ("counts.json", "actions.csv", "comparisons.csv",
                                           "persistence.csv", "contrast.json"),
}

INSTRUCTIONS = """Offline numerical review. Python 3.11 or later. Standard library only.
Extract into an empty directory, inspect the files, then run

python -I -B verify.py

The checker verifies the member manifest, recreates numerical outputs and
runs the supplied tests. It never asks for a network connection or key.
The three series directory names are neutral aliases. Series A, B and C
match the 44, 45 and 46 labels in the aggregate panel tables.
No row identifiers, notes, provider replies, paper text or illustrations.

Start with units.csv and delivery.csv. A scene can involve more than one
exposed decision. A shared reference must not become an independent pair
for inference. Do not sum rows of reuse.csv. Counts of omitted blocks
refer to the remaining net contrast. Hypothetical sign tails condition on
nonzero blocks and illustrate resolution only. Width overlap masses are
combinatorial summaries only. Neither replaces a design-based test.

Prices are internal task costs. Series B was interrupted. Bounds in partial.csv
use all scheduled pairs. Price bounds assume the missing pairs would deliver.
Series C compares two histories on the same instances. Comparisons with
blank history use some of the same decisions. The design sensitivity grid
contains hypothetical probabilities, not observed responses.

This kit starts from aggregate counts. It cannot establish source identity,
recover individual actions, audit provider calls or independently replicate
the collection process. Public release can still make matching numbers or
code recognizable. Review for disclosure and venue rules before circulation.
"""

ENTRY = '''"""Verify the distribution from an empty extraction directory."""
import hashlib
import sys
import unittest
from pathlib import Path


def run():
    root = Path(__file__).resolve().parent
    manifest = (root / "SHA256SUMS").read_text(encoding="ascii").splitlines()
    listing = {}
    for line in manifest:
        digest, name = line.split("  ", 1)
        file = root / name
        if name in listing or not file.resolve().is_relative_to(root) or file.is_symlink():
            raise ValueError("Unsafe member")
        if hashlib.sha256(file.read_bytes()).hexdigest() != digest:
            raise ValueError("Changed member " + name)
        listing[name] = digest
    actual = {file.relative_to(root).as_posix() for file in root.rglob("*") if file.is_file()}
    if actual != set(listing) | {"SHA256SUMS"}:
        raise ValueError("Unexpected extraction contents")
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(root))
    from research.paper.aggregate_review import check
    check()
    suite = unittest.defaultTestLoader.discover(str(root / "tests"))
    result = unittest.TextTestRunner().run(suite)
    if not result.wasSuccessful() or result.skipped or not result.testsRun:
        raise SystemExit(1)
    print("Verified members and passed tests", len(actual), result.testsRun)


if __name__ == "__main__":
    run()
'''

FORBIDDEN = re.compile(
    rb"(?i)https?://|@|(?:[a-z]:[\\/])|\.(?:git|runs|env)\b|"
    rb"\b(?:owner|user_id|prompt|session_id|slot|raw_body|message_id|history_id|"
    rb"response_body|request_id|api_key|access_token|authorization|hostname|email|"
    rb"token|provider_id|credential|passphrase)\b|[0-9a-f]{32,}"
)


TARIFF_FILES = ("roles.csv", "persistence.csv", "charges.csv", "bounds.csv",
                "contrasts.csv", "marginal-limits.csv")
TARIFF_HELP = """
Additional paired pricing checks
Run python -I -B verify.py as above. The extra tests compare role totals,
joint deliveries, distinct blank charges and feasible overlap counts.
Under tariff-roles, marginal-limits.csv is computed from the earlier
single-price tables, with the two solution menus identified by their
price ranks. It lists compatible pairs of counts under those margins.
Read the rows for one source as alternatives, never as observations.
Only multi-solution tasks enter those ranges. The interrupted series
keeps the missing decisions. A zero count with no opportunity cannot
measure a probability of memory helping.

The other five role tables are supplied aggregate results. They include
cross-tariff matches. Their consistency can be checked, but the private
links cannot be recovered or independently verified from this kit.
"""


def inputs(tariffs=False):
    modules = [PAPER / (name + ".py") for name in MODULES]
    tests = [Path("tests") / ("test_" + name + ".py") for name in TESTS]
    data = [folder / name for folder, names in TABLES.items() for name in names]
    if tariffs:
        modules.extend([PAPER / "tariff_checks.py", PAPER / "tariff_support.py"])
        tests.append(Path("tests/test_tariff_support.py"))
        data.extend(CHECKS / "tariff-roles" / name for name in TARIFF_FILES)
    return modules + tests + data


def neutral(text):
    for old, new in RENAME.items():
        text = text.replace(old, new)
    return text


def members(tariffs=False):
    help_text = INSTRUCTIONS + (TARIFF_HELP if tariffs else "")
    result = {"HOWTO.txt": help_text.encode(), "verify.py": ENTRY.encode()}
    for relative in inputs(tariffs):
        file = BASE / relative
        require(file.resolve().is_relative_to(BASE) and not file.is_symlink(), "Unexpected input")
        name = neutral(relative.as_posix())
        require(name not in result, "Duplicate member")
        text = file.read_text(encoding="utf-8")
        if file.suffix == ".py":
            text = neutral(text)
        result[name] = text.encode("utf-8")
    for name, raw in result.items():
        require(not FORBIDDEN.search(name.encode()) and not FORBIDDEN.search(raw),
                "Review needed for " + name)
    manifest = "".join(hashlib.sha256(data).hexdigest() + "  " + name + "\n"
                       for name, data in sorted(result.items()))
    result["SHA256SUMS"] = manifest.encode("ascii")
    return result


def build(tariffs=False):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for name, raw in sorted(members(tariffs).items()):
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, raw, compress_type=zipfile.ZIP_STORED)
    return out.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="Create a new zip without overwriting any file.")
    parser.add_argument("--tariffs", action="store_true", help="Include paired price diagnostics.")
    args = parser.parse_args()
    raw = build(args.tariffs)
    if args.out:
        require(args.out.suffix == ".zip", "Use a zip file")
        with args.out.open("xb") as file:
            file.write(raw)
    print("Numerical review bytes and SHA256", len(raw), hashlib.sha256(raw).hexdigest())


if __name__ == "__main__":
    main()
