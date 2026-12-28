"""Draw the v65 charge breakdown from checked anonymous counts, or two synthetic cases."""

import json
from pathlib import Path
import sys

import matplotlib as mpl
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3]))
sys.path.insert(0, str(HERE.parents[1] / "release-v64-awm-main"))
from fee_overview import INK, MUTED, RUST, TEAL, font_name
from rigidity_benchmark.rollup_cue_invoice import PAIRS, PRICES
from rigidity_benchmark.rollup_cue_public import verify_summary
from rigidity_benchmark.rollup_cue_report import ARM, CONFLICT, GAP, PRICE, charges


def _draw(panels, target, *, synthetic):
    width, height, step = 282 + 514*len(panels), 814, 514
    with mpl.rc_context({"font.family": font_name(), "axes.unicode_minus": False}):
        fig = Figure(figsize=(width/100, height/100), dpi=120, facecolor="white")
        canvas = FigureCanvasAgg(fig)
        ax = fig.add_axes([0, 0, 1, 1], xlim=(0, width), ylim=(height, 0))
        ax.set_axis_off()
        texts = []

        def label(x, y, msg, size=13, color=INK, align="center", bold=False):
            texts.append(ax.text(x, y, msg, fontsize=size, ha=align, va="center", color=color,
                                 weight="bold" if bold else "normal"))

        def line(x0, y0, x1, y1, color="#d2dce0"):
            ax.plot([x0, x1], [y0, y1], lw=0.9, color=color, zorder=1)

        title = ("合成反例  /  相同的总费用差，两种不同的冲突表现" if synthetic else
                 "两解任务  /  哪些情况下多付，哪些情况下少付？")
        label(36, 47, title, 21, align="left", bold=True)
        label(36, 92, "每行 32 份经历。色条表示共同交付时，左侧材料比右侧材料少付或多付的次数。"
              "每次相差 12 个环境费用单位。", 13, MUTED, align="left")
        label(36, 192, "旧线索指向贵解", 12, MUTED, align="left")
        label(204, 192, "价格", 12, MUTED)
        for i, desc in enumerate(("仅字母", "仅行号", "两者", "均未")):
            y = 213 + 111*i
            if i % 2 == 0:
                ax.add_patch(Rectangle((24, y), width-48, 111, fc="#f4f7f9", ec="none", zorder=0))
            label(36, y+55, desc, 14, align="left", bold=True)
            for j, p in enumerate(PRICES):
                label(204, y+31+49*j, PRICE[p], 13, MUTED)
        line(30, 213, width-30, 213)
        line(30, 657, width-30, 657)
        label(36, 691, "合计", 14, align="left", bold=True)
        line(30, 724, width-30, 724)

        maximum = max(c[k] for _, counts in panels for pair in counts.values()
                      for c in pair.values() for k in ("higher", "lower"))
        scale = 105 / max(8, 4*((maximum+3)//4))
        for column, (name, counts) in enumerate(panels):
            x = 245 + step*column
            zero = x+161
            label(x+256, 148, name, 16, bold=True)
            if column:
                line(x, 126, x, 708)
            for side, color, text in ((-1, TEAL, "少付次数"), (1, RUST, "多付次数")):
                label(zero+side*76, 192, text, 12, color)
            label(x+367, 192, "费用差", 12, MUTED)
            label(x+462, 192, "共同交付", 12, MUTED)
            line(zero, 216, zero, 651, "#8498a3")

            def amounts(y, n, high, low, total=False):
                if n:
                    for side, value, color in ((-1, low, TEAL), (1, high, RUST)):
                        length = value*scale if not total else 64
                        if not total and value:
                            ax.add_patch(Rectangle((zero, y-7), side*length, 14, fc=color, ec="none", zorder=2))
                        label(zero+side*(length+12), y, value, 12, color,
                              align="left" if side > 0 else "right", bold=total)
                else:
                    label(zero, y, "—    —", 12, MUTED)
                diff = GAP*(high-low)
                color = RUST if diff > 0 else TEAL if diff < 0 else MUTED
                label(x+367, y, (f"{diff:+}" if diff else "0") if n else "—", 13, color, bold=total)
                label(x+462, y, f"{n}/{256 if total else 32}", 12, MUTED, bold=total)

            cells = [counts[c][p] for c in CONFLICT for p in PRICES]
            for i, c in enumerate(cells):
                amounts(244 + 111*(i//2) + 49*(i%2), c["joint"], c["higher"], c["lower"])
            amounts(691, *(sum(c[k] for c in cells) for k in ("joint", "higher", "lower")), total=True)

        note = ("甲、乙的四项方向判据都通过。甲在仅字母指向贵解时多付，乙在仅行号指向贵解时少付。"
                if synthetic else "前两列是预定对照。第三列仅作描述。字母与工具字段仍绑定。")
        label(36, 751, note, 13, align="left")
        label(36, 784, "同类两行同时改变价格、名称和行序。费用差为左方减右方。无共同交付的差额留空（—）。",
              12, MUTED, align="left")
        canvas.draw()
        boxes = [item.get_window_extent(canvas.get_renderer()) for item in texts]
        if any(a.overlaps(b) for i, a in enumerate(boxes) for b in boxes[:i]):
            raise ValueError("Overlapping text")
        if any(not (0 <= a.x0 < a.x1 <= fig.bbox.width and 0 <= a.y0 < a.y1 <= fig.bbox.height)
               for a in boxes):
            raise ValueError("Text outside figure")
        with Path(target).open("xb") as out:
            fig.savefig(out, format="png", metadata={"Software": "matplotlib"})


def draw(summary, target):
    verify_summary(summary)
    panels = [(ARM[lhs]+" − "+ARM[rhs], charges(summary, lhs+"_vs_"+rhs))
              for lhs, rhs in PAIRS]
    _draw(panels, target, synthetic=False)


def example(target):
    from rigidity_benchmark.awm64_design import build
    from tests.test_rollup_cue_report import scenario

    groups = build("3"*64)["main35"]
    panels = [(prefix+"  /  自写流程 − 事实", charges(scenario(groups, policy)[0], "procedure_vs_facts"))
              for prefix, policy in (("甲", "cost"), ("乙", "saving"))]
    _draw(panels, target, synthetic=True)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("cue_bills.py <anonymous-summary.json | --example> new-image.png")
    if sys.argv[1] == "--example":
        example(sys.argv[2])
    else:
        draw(json.loads(Path(sys.argv[1]).read_bytes()), sys.argv[2])
