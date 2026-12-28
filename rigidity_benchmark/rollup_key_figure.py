"""v66 price and cue chart. Input is a checked anonymous release, never individual runs."""

from argparse import ArgumentParser
from io import BytesIO
from pathlib import Path
from typing import NamedTuple

from .rollup_key_margins import delivered
from .rollup_key_public import parse_summary, verify_summary
from .rollup_key_recount import PRICES
from .rollup_key_report import ARMS_ZH, CUES_ZH, RATE


ORDER = ("procedure", "facts", "awm_rule")
CONTROLS = ORDER[1:]
INK, MUTED, GRID = "#142F42", "#455F70", "#CED9DD"
LESS, MORE = "#006761", "#A03915"
WIDTH, HEIGHT = 1400, 790
UNIT = 3.25  # Every half-axis covers 32 orders, regardless of the sample.


class Comparison(NamedTuple):
    joint: int
    fewer: int
    more: int

    def labels(self):
        if self.joint == 0:
            return "0", "—", "—"
        return str(self.joint), str(self.fewer), str(self.more)


class Row(NamedTuple):
    price: str
    cue: str
    delivered_counts: tuple
    pairs: tuple


def _comparison(data, control, price, cue):
    bills = data["science"]["comparisons"]["procedure_vs_"+control]["bills"][cue][price]
    return Comparison(bills["joint"], bills["lower"], bills["higher"])


def rows(data, *, synthetic):
    verify_summary(data, synthetic=synthetic)
    lines = []
    for price in PRICES:
        for cue in CUES_ZH:
            counts = [data["cells"][a][price][cue] for a in ORDER]
            ratios = tuple(f'{r["costly"]}/{delivered(r)}' for r in counts)
            pairs = tuple(_comparison(data, a, price, cue) for a in CONTROLS)
            lines.append(Row(price, cue, ratios, pairs))
    return lines


def _font():
    from matplotlib.font_manager import FontProperties, findfont

    for name in ("Microsoft YaHei", "Noto Sans CJK SC", "Source Han Sans SC"):
        try:
            findfont(FontProperties(family=name), fallback_to_default=False)
            return name
        except ValueError:
            continue
    raise RuntimeError("Install a Chinese font to render the chart")


def _check_layout(canvas, ax):
    canvas.draw()
    bounds = canvas.figure.bbox
    seen = []
    for text in ax.texts:
        rect = text.get_window_extent(canvas.get_renderer()).padded(1.5)
        if not (bounds.contains(rect.x0, rect.y0) and bounds.contains(rect.x1, rect.y1)):
            raise ValueError("Chart text is clipped")
        if any(rect.overlaps(other) for other in seen):
            raise ValueError("Chart labels overlap")
        seen.append(rect)
    for bar in ax.patches:
        if bar.get_gid() and any(bar.get_window_extent().overlaps(r) for r in seen):
            raise ValueError("A cost bar overlaps a number")


def _draw(ax, lines, synthetic):
    from matplotlib.patches import Rectangle

    def label(x, y, message, size=13, color=INK, *, left=False, strong=False):
        ax.text(x, y, message, fontsize=size, color=color, va="center",
                ha="left" if left else "center", weight="bold" if strong else "normal")

    def rule(x, y, end_x, end_y):
        ax.plot([x, end_x], [y, end_y], color=GRID, lw=0.9, zorder=1)

    label(30, 43, "两解订单中，自写流程组在哪些情况下多付了？", 21, left=True, strong=True)
    label(1242, 43, "合成示例  /  非实测" if synthetic else "v66  /  同题对照",
          14, MORE if synthetic else MUTED, strong=True)
    label(30, 89, "每行 32 份经历。三组面对相同订单，贵解比低价解多花 12 个费用单位。"
          "原价和改价使用同一批经历。", 13, MUTED, left=True)
    rule(30, 120, WIDTH-30, 120)
    columns = (298, 420, 560)
    panels = (646, 1016)
    label(420, 154, "贵解数 / 交付数", 15, strong=True)
    label(56, 197, "价格", 12, MUTED)
    label(167, 197, "旧线索", 12, MUTED)
    for x, arm in zip(columns, ORDER, strict=True):
        label(x, 197, ARMS_ZH[arm], 12, MUTED)
    for x, control in zip(panels, CONTROLS, strict=True):
        label(x+182, 154, "自写流程 对 "+ARMS_ZH[control], 15, strong=True)
        label(x+46, 197, "共同交付", 12, MUTED)
        label(x+152, 197, "少付次数", 12, LESS, strong=True)
        label(x+291, 197, "多付次数", 12, MORE, strong=True)
        rule(x, 136, x, 676)

    for i, line in enumerate(lines):
        y = 250 + 57*i
        if line.cue in ("name_only", "key_only"):
            ax.add_patch(Rectangle((24, y-28.5), WIDTH-48, 57, fc="#F1F6F7", ec="none", zorder=0))
        if i % 4 == 0:
            label(56, y+85.5, RATE[line.price], 14, strong=True)
            rule(30, y-28.5, WIDTH-30, y-28.5)
        label(167, y, CUES_ZH[line.cue], 13)
        for x, ratio in zip(columns, line.delivered_counts, strict=True):
            label(x, y, ratio, 14, strong=x == columns[0])
        for x, pair in zip(panels, line.pairs, strict=True):
            joint, fewer, more = pair.labels()
            label(x+46, y, joint)
            label(x+102, y, fewer, 13, LESS, strong=bool(pair.fewer))
            label(x+350, y, more, 13, MORE, strong=bool(pair.more))
            axis = x+226
            if not pair.joint:
                continue
            rule(axis-32*UNIT, y, axis+32*UNIT, y)
            rule(axis, y-14, axis, y+14)
            for side, count, color in ((-1, pair.fewer, LESS), (1, pair.more, MORE)):
                if count:
                    ax.add_patch(Rectangle((axis, y-8), side*UNIT*count, 16, fc=color, ec="none",
                                           gid="less" if side < 0 else "more", zorder=2))

    rule(30, 677.5, WIDTH-30, 677.5)
    label(30, 714, "底色标出旧流名和旧提交字段指向不同方案的条件。右侧只比较双方都交付的订单，"
          "每侧满格 32 次，中线两侧分别计数。", 12, MUTED, left=True)
    label(30, 749, "0/0 表示该组没有交付。— 表示没有可比订单。共同交付数减去少付和多付次数即为同价次数。"
          "未交付费用另列。", 12, MUTED, left=True)


def render(data, *, synthetic):
    lines = rows(data, synthetic=synthetic)
    import matplotlib as mpl
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    with mpl.rc_context({"font.family": _font(), "axes.unicode_minus": False}):
        fig = Figure(figsize=(WIDTH/100, HEIGHT/100), dpi=120, facecolor="white")
        canvas = FigureCanvasAgg(fig)
        ax = fig.add_axes([0, 0, 1, 1], xlim=(0, WIDTH), ylim=(HEIGHT, 0))
        ax.set_axis_off()
        _draw(ax, lines, synthetic)
        _check_layout(canvas, ax)
        image = BytesIO()
        canvas.print_png(image, metadata={"Software": "v66 anonymous chart"})
        return image.getvalue()


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("summary", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--synthetic", action="store_true")
    mode.add_argument("--settled", action="store_true")
    output = parser.add_mutually_exclusive_group(required=True)
    output.add_argument("--write", type=Path)
    output.add_argument("--check", type=Path)
    args = parser.parse_args(argv)
    data = parse_summary(args.summary.read_bytes(), synthetic=args.synthetic)
    png = render(data, synthetic=args.synthetic)
    if args.write:
        with args.write.open("xb") as handle:
            handle.write(png)
    elif args.check.read_bytes() != png:
        raise ValueError("Chart differs from the checked summary or renderer")


if __name__ == "__main__":
    main()
