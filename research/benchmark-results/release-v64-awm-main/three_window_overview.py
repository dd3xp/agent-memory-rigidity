"""Render the observed three-window comparison from verified anonymous totals."""

import json
from pathlib import Path
import sys

import matplotlib as mpl
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from fee_overview import font_name, signed, INK, MUTED, RUST, TEAL


HERE = Path(__file__).resolve().parent
LABELS = {"facts": "只给事实", "procedure": "自写流程",
          "awm_lm": "AWM 模型归纳", "awm_rule": "AWM 规则抽取"}


def old_counts(summary, arm, width, price):
    # The rule comparison has all 32 fact replies in every cell.
    method, side = ("awm_rule", "facts") if arm == "facts" else (arm, "memory")
    row = summary["methods"][method]["by_setting"][f"{width}-{price}"]
    return row[side + "_old"], row["n"]


def draw(summary, target):
    sys.path.insert(0, str(HERE.parents[2]))
    from rigidity_benchmark.awm64_window_public import verify_summary
    verify_summary(summary)
    with mpl.rc_context({"font.family": font_name(), "axes.unicode_minus": False}):
        fig = Figure(figsize=(15.6, 9.4), dpi=120, facecolor="white")
        FigureCanvasAgg(fig)
        ax = fig.add_axes([0, 0, 1, 1], xlim=(0, 1560), ylim=(940, 0))
        ax.set_axis_off()

        def label(x, y, text, size=14, color=INK, weight=False, align="center"):
            ax.text(x, y, str(text), fontsize=size, color=color, ha=align, va="center",
                    weight="bold" if weight else "normal")

        def line(x1, y1, x2, y2, width=1, color="#d4dfe5"):
            ax.plot([x1, x2], [y1, y2], linewidth=width, color=color, zorder=0)

        label(54, 52, "改价后，模型还会沿用旧解吗？", 25, weight=True, align="left")
        label(54, 100, "Gemini 3.1 Flash-Lite    /    32 份练习经历    /    选旧解次数与已收答卷数",
              14, MUTED, align="left")
        legend = [(1030, TEAL, "o", "原价 · 旧解最省"), (1270, RUST, "s", "改价 · 旧解贵 12")]
        for x, color, marker, title in legend:
            ax.scatter(x, 73, s=85, color=color, marker=marker)
            label(x+22, 73, title, 14, color, True, "left")
        for row, title in enumerate(LABELS.values()):
            label(54, 245+75*row, title, 16, weight=True, align="left")
        for pos, w in enumerate((2, 8, 16)):
            left = 310 + pos * 409
            label(left+147, 148, f"{w} 种可行解", 16, weight=True)
            for tick in range(0, 101, 25):
                x = left + 2.8 * tick
                label(x, 184, f"{tick}%", 12, MUTED)
                line(x, 208, x, 508, .9, "#dae4e9")
            for row, arm in enumerate(LABELS):
                for price, dy, color, marker in (("stable", -15, TEAL, "o"), ("changed", 15, RUST, "s")):
                    old, available = old_counts(summary, arm, w, price)
                    y = 245 + 75 * row + dy
                    x = left + 280 * old / available
                    line(left, y, x, y, 2.6, color)
                    ax.scatter(x, y, s=72, color=color, marker=marker)
                    label(x+16, y, f"{old}/{available}", 13, color, True, "left")

        line(53, 535, 1507, 535)
        label(54, 578, "同一道改价题，附加记忆与只给事实相比", 18, weight=True, align="left")
        label(1506, 580, "按实际配齐的题数统计", 14, MUTED, align="right")
        columns = (375, 546, 711, 871, 1062, 1246, 1428)
        for x, title in zip(columns, ("可比题数", "转入旧解", "转出旧解", "旧解净增", "双方交付", "多付 / 少付", "总费用差")):
            label(x, 638, title, 14, MUTED)
        line(54, 662, 1507, 662)
        for index, arm in enumerate(tuple(LABELS)[1:]):
            y = 694 + 50 * index
            pair = summary["methods"][arm]["changed_multi"]
            label(54, y, LABELS[arm], 15, weight=True, align="left")
            values = (pair["n"], pair["to_old"], pair["from_old"], signed(pair["to_old"] - pair["from_old"]),
                      pair["joint"], f'{pair["higher"]} / {pair["lower"]}',
                      signed(pair["excess"]) if pair["joint"] else "—")
            for col, (x, value) in enumerate(zip(columns, values, strict=True)):
                label(x, y, value, 16, weight=col in (3, 6))
        line(54, 824, 1507, 824)
        label(54, 860, "上图各条件用自己的已收答卷数。两份结果未知，分别在 2 解改价自写流程、16 解原价 AWM 模型归纳。",
              13, MUTED, align="left")
        label(54, 900, "转入指只给事实时未选旧解，附加记忆后选旧解。转出方向相反。费用只比较双方交付的题，正数表示多付。",
              13, MUTED, align="left")
        fig.savefig(target, format="png", metadata={"Software": "matplotlib"})


if __name__ == "__main__":
    draw(json.loads((HERE / "three-window-aggregates.json").read_bytes()), HERE / "three-window-outcomes.png")
