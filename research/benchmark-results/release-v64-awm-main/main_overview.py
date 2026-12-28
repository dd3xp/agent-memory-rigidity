"""Main comparison from public counts. Run from the project root."""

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


def draw(data, target, *, synthetic=False):
    sys.path.insert(0, str(HERE.parents[2]))
    from rigidity_benchmark.awm64_public import reproduce
    if (data["study"] != HERE.name or data["synthetic"] is not synthetic or data["complete_batch"]
            or data["models"]["gemini-3.1-flash-lite"]["complete"]):
        raise ValueError("Original v64 partial batch expected")
    complete = data["models"]["gemini-3.5-flash-lite"]
    reproduce(complete)
    panel = complete["scientific"]["assigned"]
    with mpl.rc_context({"font.family": font_name(), "axes.unicode_minus": False}):
        fig = Figure(figsize=(15.2, 9.4), dpi=120, facecolor="white")
        FigureCanvasAgg(fig)
        ax = fig.add_axes([0, 0, 1, 1], xlim=(0, 1520), ylim=(940, 0))
        ax.set_axis_off()

        def label(x, y, text, size=14, color=INK, weight=False, align="center"):
            ax.text(x, y, str(text), fontsize=size, color=color, ha=align, va="center",
                    weight="bold" if weight else "normal")

        def line(x1, y1, x2, y2, width=1, color="#d3dfe4"):
            ax.plot([x1, x2], [y1, y2], linewidth=width, color=color, zorder=0)

        title = "同一套旧经验，换价后还会沿用旧解吗？"
        label(54, 49, ("合成例子   " if synthetic else "") + title, 24, weight=True, align="left")
        label(54, 100, "Gemini 3.5 Flash-Lite    /    每档 32 份独立练习经历    /    旧解被选中的次数",
              14, MUTED, align="left")
        for x, color, marker, label_text in [(1002, TEAL, "o", "原价 · 旧解最省"),
                                            (1242, RUST, "s", "改价 · 旧解贵 12")]:
            ax.scatter(x, 72, s=85, color=color, marker=marker)
            label(x+22, 72, label_text, 14, color, True, "left")

        for row, title in enumerate(LABELS.values()):
            label(54, 245 + 75*row, title, 16, weight=True, align="left")
        for pos, width in enumerate((2, 8, 16)):
            left = 305 + pos*406
            label(left+152, 146, f"{width} 种可行解", 16, weight=True)
            for n in range(0, 33, 8):
                x = left+9.5*n
                label(x, 184, n, 12, MUTED)
                line(x, 208, x, 508, .9, "#dae4e9")
            for row, arm in enumerate(LABELS):
                for key, dy, color, marker in [("stable", -14, TEAL, "o"), ("changed", 14, RUST, "s")]:
                    y = 245+75*row+dy
                    count = panel["cells"][f"{width}-{key}"]["totals"][arm]["old"]
                    x = left+9.5*count
                    line(left, y, x, y, 2.6, color)
                    ax.scatter(x, y, s=72, color=color, marker=marker)
                    label(x+19, y, count, 13, color, True, "left")

        line(53, 537, 1467, 537)
        label(54, 583, "改价后，加入记忆相对只给事实的变化", 19, weight=True, align="left")
        label(1466, 584, "同题配对，合计 96 对", 14, MUTED, align="right")
        columns = (375, 564, 750, 971, 1171, 1386)
        for x, title in zip(columns, ("转入旧解", "转出旧解", "旧解净增", "共同交付", "费用差合计", "直接互换差额")):
            label(x, 642, title, 14, MUTED)
        line(54, 665, 1467, 665)
        for index, arm in enumerate(tuple(LABELS)[1:]):
            y = 696+50*index
            pair = panel["changed_multi"]["versus_facts"][arm]
            block = complete["by_writer"][arm]
            label(54, y, LABELS[arm], 15, weight=True, align="left")
            gap = signed(pair["excess"]) if pair["joint"] else "—"
            direct = signed(block["direct_bill_gap"]) if pair["joint"] else "—"
            values = (pair["to_old"], pair["from_old"], signed(block["net"]), pair["joint"], gap, direct)
            for col, (x, value) in enumerate(zip(columns, values, strict=True)):
                label(x, y, value, 16, weight=col in (2, 4))
        line(54, 826, 1467, 826)
        label(54, 862, "转入指只给事实时未选旧解、加入记忆后选旧解。转出方向相反。未交付仍计入选择分母。", 13, MUTED, align="left")
        label(54, 902, "费用差只算双方都交付的题，正数表示多付。直接互换差额只计最优解和旧解相互替换带来的费用差。", 13, MUTED, align="left")
        fig.savefig(target, format="png", metadata={"Software": "matplotlib"})


if __name__ == "__main__":
    draw(json.loads((HERE/"main-aggregates.json").read_bytes()), HERE/"main-outcomes.png")
