"""Rebuild edit geometry and check the released aggregate claims in a portable review."""

import csv
import hashlib
import io
import json
import zipfile
from pathlib import Path

from .ledger_checks import analyze
from .ledger_edits import require

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "research" / "benchmark-results"
CONTROLS = RESULTS / "identification-controls"
OUTPUT = CONTROLS / "ledger-edits"
SOURCES = {44: ("priced-rollup", "price-reversal"),
           45: ("price-replication", "price-replication"),
           46: ("history-exchange", "price-exchange")}
PANELS = {"v44_up": (44, True), "v45_up": (45, True),
          "v46_same": (46, False), "v46_up": (46, True)}
MOVES = ("common", "both", "enter", "exit", "neither", "higher", "lower",
         "equal", "change_in_total_gap")


def read_rows(path):
    with path.open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


def as_csv(rows):
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=rows[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue().encode("ascii")


def frozen(study):
    name, pool = SOURCES[study]
    protocol = ROOT / "research" / "protocols" / f"{name}-v{study}.json"
    record = json.loads(protocol.read_bytes())
    bank = (CONTROLS / pool / "control.json").read_bytes()
    plan = (RESULTS / f"release-v{study}-{name}" / "plan.json").read_bytes()
    for tag, content in (("plan", plan), ("control", bank)):
        require(hashlib.sha256(content).hexdigest() == record[tag + "_sha256"],
                "Published input differs from its protocol")
    return json.loads(bank)["blocks"], json.loads(plan)["schedule"]


def sheets(study, changed):
    """Remove permutations and complementary labels while keeping each current price."""
    blocks, schedule = frozen(study)
    require(sorted(g["owner"] for g in schedule) == list(range(1, 7)), "Missing block")
    result = []
    for g in schedule:
        block = blocks[g["owner"] - 1]
        require(block["number"] == g["owner"], "Wrong task")
        sign = -1 if (g.get("cheap_before", "a") == "b") ^ changed else 1
        result.append(dict(amounts=block["amounts"], growing=block["growing"],
                           offsets=[sign * rate for rate in block["offsets"]]))
    return sorted(result, key=lambda x: (x["amounts"], x["growing"], x["offsets"]))


def panel_data(label, settings, widths, steps):
    panel = {"sheets": sheets(*settings)}
    for scope in ("available", "common"):
        chosen = [r for r in widths if r["panel"] == label and r["scope"] == scope]
        chosen.sort(key=lambda r: int(r["width"]))
        require([r["width"] for r in chosen] == ["2", "3", "4"], "Missing width")
        for row in chosen:
            require(int(row["operations_per_arm"]) == 7 * int(row["pairs"])
                    and int(row["blank_old"]) == 0 and int(row["from_old"]) == 12 * int(row["old"])
                    and int(row["joint_gap"]) == int(row["from_old"]) + int(row["other"]),
                    "Unverified reference or price split")
        panel[scope] = [[int(r[k]) for k in ("pairs", "old", "interior", "joint_gap")] for r in chosen]
    edges = sorted((r for r in steps if r["panel"] == label), key=lambda r: r["widths"])
    require([r["widths"] for r in edges] == ["2-3", "2-4", "3-4"], "Incomplete links")
    panel["transitions"] = [[int(r[k]) for k in MOVES] for r in edges]
    return panel


def inputs():
    source = CONTROLS / "price-ladders"
    widths = read_rows(source / "conditions.csv")
    steps = read_rows(source / "transitions.csv")
    require(len(widths) == 24 and len(steps) == 12, "Unexpected ladder rows")
    return {k: panel_data(k, s, widths, steps) for k, s in PANELS.items()}


TABLES = ("opportunities.csv", "limits.csv", "disclosure.csv")


def verify():
    from . import price_ladders

    price_ladders.verify()
    tables = analyze(inputs())
    for name, rows in zip(TABLES, tables, strict=True):
        require(as_csv(rows) == (OUTPUT / name).read_bytes(), "Edited public table")
    return tables


RUNNER = '''"""Offline only. The tables depend on stated margins, not individual decisions."""
import csv
import io
import json
from pathlib import Path
import sys

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root))
from audit.ledger_checks import analyze


def check():
    data = json.loads((root / "inputs.json").read_bytes())
    if sorted(data) != ["A", "B", "C", "D"]:
        raise ValueError("Unexpected panels")
    for name, rows in zip(("opportunities", "limits", "disclosure"), analyze(data), strict=True):
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=rows[0], lineterminator="\\n")
        writer.writeheader()
        writer.writerows(rows)
        if (root / (name + ".csv")).read_bytes() != buf.getvalue().encode("ascii"):
            raise ValueError("Inconsistent " + name)
    print("Checked geometry, attainable totals and linkage risk for four panels.")
    print("No row-level actions. Conditional on provided menus and totals.")


if __name__ == "__main__":
    check()
'''


def build():
    """Allowlist the inputs and programs. Do not copy plans, schedules or action files."""
    labels = {k: v for k, v in zip(sorted(PANELS), "ABCD", strict=True)}
    tables = verify()
    reduced = {labels[k]: v for k, v in inputs().items()}
    files = {"inputs.json": json.dumps(reduced, sort_keys=True, indent=2).encode("ascii") + b"\n",
             "verify.py": RUNNER.encode("ascii"), "audit/__init__.py": b""}
    for name in ("ledger_edits", "ledger_checks"):
        files[f"audit/{name}.py"] = Path(__file__).with_name(name + ".py").read_text(
            encoding="utf8").encode("ascii")
    for name, rows in zip(TABLES, tables, strict=True):
        files[name] = as_csv([dict(r, panel=labels[r["panel"]]) for r in rows])
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        for name, data in sorted(files.items()):
            entry = zipfile.ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            z.writestr(entry, data, compress_type=zipfile.ZIP_STORED)
    return buffer.getvalue()


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="Optional new zip for offline checking")
    args = parser.parse_args()
    data = build()
    if args.out:
        require(args.out.suffix == ".zip", "Expected zip output")
        with args.out.open("xb") as f:
            f.write(data)
    print(len(data), hashlib.sha256(data).hexdigest())


if __name__ == "__main__":
    main()
