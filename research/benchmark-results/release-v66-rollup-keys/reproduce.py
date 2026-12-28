"""Check the public aggregate identities and recreate both v66 outputs without model access."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))

from rigidity_benchmark.rollup_key_public import parse_summary
from rigidity_benchmark.rollup_key_report import render as render_text


def check_totals(data):
    expected = {
        "facts": (220, 8, 28, 730, 5842),
        "procedure": (210, 35, 11, 298, 6108),
        "awm_rule": (228, 2, 26, 684, 5768),
    }
    for arm, (low, high, refused, charges, total) in expected.items():
        rows = [c for price in data["cells"][arm].values() for c in price.values()]
        counts = tuple(sum(row[k] for row in rows)
                       for k in ("cheap", "costly", "rejected", "rejected_charges", "not_submitted"))
        if counts != (low, high, refused, charges, 0) or 22*low + 34*high + charges != total:
            raise ValueError("Delivery totals differ from the report.")
    for reference, expected_gap in (("facts", (217, 276, 266, 17)),
                                    ("awm_rule", (222, 384, 340, 15))):
        prices = data["spending"]["procedure_vs_" + reference].values()
        paired = sum(row["both"]["count"] for row in prices)
        joint = sum(row["both"]["focus"] - row["both"]["reference"] for row in prices)
        gap = sum(row["all"]["focus"] - row["all"]["reference"] for row in prices)
        extra = sum(row["focus_only"]["count"] - row["reference_only"]["count"] for row in prices)
        if (paired, joint, gap, extra) != expected_gap:
            raise ValueError("Paired expenditure or delivery difference has changed.")


def verify(folder, check_figure=True):
    data = parse_summary((folder/"summary.json").read_bytes(), synthetic=False)
    check_totals(data)
    text = render_text(data, synthetic=False)
    if text != (folder/"TABLES.zh-CN.md").read_text(encoding="utf8"):
        raise ValueError("The checked tables differ from the saved document.")
    if check_figure:
        from rigidity_benchmark.rollup_key_figure import render
        raw = render(data, synthetic=False)
        if raw != (folder/"COSTS.png").read_bytes():
            raise ValueError("Check the renderer, font and figure before using this image.")


if __name__ == "__main__":
    if sys.argv[1:] not in ([], ["--tables-only"]):
        raise SystemExit("Expected no options or --tables-only")
    verify(HERE, not sys.argv[1:])
    print("v66 aggregate and tables match." if sys.argv[1:] else "v66 aggregate, tables and figure match.")
