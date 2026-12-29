"""Order copies and operation fees, rendered only from a checked v68 aggregate."""

from io import BytesIO
from itertools import product
from typing import NamedTuple

from .rollup_context_public import validate
from .rollup_context_review import FOUR, LAYOUTS, PRICES, STARTS
from .rollup_context_tables import ARM, LAYOUT, MOVE
from .rollup_scope_tables import GAP, PRICE, _p, _signed

ORDER = (*FOUR, "facts")
INK, SOFT, GRID = "#122F46", "#415D70", "#CCD9E0"
CHEAP, COSTLY, INCOMPLETE = "#18716D", "#B24716", "#828998"
WIDTH, HEIGHT = 1440, 1224
ORIGIN = {"stable": 308, "changed": 878}
CHANGES = ("1", "0", "-1")


class Prices(NamedTuple):
    comparable: int
    # Pairs in tariff order. The direction is always start to near.
    saved: tuple
    spent: tuple

    def net(self, index):
        if not self.comparable:
            return None
        return 12 * (self.saved[index] - self.spent[index])


def paired_prices(table):
    """Count the same histories at both tariffs. Never compare different marginals."""
    n = sum(table[a][b] for a, b in product(CHANGES, repeat=2))
    # Values represent changes in old-plan use. Old is cheap only at first.
    saved = (sum(table["1"][v] for v in CHANGES), sum(table[v]["-1"] for v in CHANGES))
    spent = (sum(table["-1"][v] for v in CHANGES), sum(table[v]["1"] for v in CHANGES))
    return Prices(n, saved, spent)


def _draw(ax, data, checks, synthetic):
    from matplotlib.patches import Rectangle

    def label(x, y, text, size=13, color=INK, *, left=False, bold=False):
        ax.text(x, y, str(text), va="center", ha="left" if left else "center",
                fontsize=size, color=color, weight="bold" if bold else "normal")

    def line(x, y, end, bottom=None, color=GRID):
        ax.plot([x, end], [y, y if bottom is None else bottom], color=color, lw=.9, zorder=1)

    def bar(x, y, width, color, height=17):
        if width:
            ax.add_patch(Rectangle((x, y-height/2), width, height, facecolor=color,
                                   edgecolor="none", gid="orders", zorder=2))

    def heading(x, y, text):
        label(x, y, text, 15, bold=True, left=True)

    def row(values, y, *, header=False):
        for x, text in zip((325, 522, 710, 892, 1094, 1314), values, strict=True):
            label(x, y, text, 12 if header else 13, SOFT if header else INK)

    label(36, 41, "旧订单放在记忆旁，哪组会少花钱？", 22, bold=True, left=True)
    label(1246, 41, "合成测试  /  非实测" if synthetic else "v68  /  两解订单",
          14, COSTLY if synthetic else SOFT, bold=True)
    label(36, 90, "上图每行 32 单，按费用排列。各行共用同一批经历。", 13, SOFT, left=True)
    for x, color, text in ((720, CHEAP, "低价  22"), (930, COSTLY, "高价  34"),
                           (1140, INCOMPLETE, "未交付或未知")):
        bar(x, 90, 16, color, 16)
        label(x+27, 90, text, 13, color if color != INCOMPLETE else SOFT, left=True)
    line(36, 120, WIDTH-36)
    heading(36, 156, "交付与选价")
    label(36, 196, "材料", 12, SOFT, left=True)
    label(175, 196, "副本位置", 12, SOFT, left=True)
    for price, x in ORIGIN.items():
        heading(x, 156, PRICE[price] + ("    旧解便宜" if price == "stable" else "    旧解更贵"))
        for k in range(0, 33, 8):
            label(x+8*k, 196, k, 11, SOFT)
        for j, name in enumerate(("高价 / 交付", "被拒", "拒绝费")):
            label(x+(330, 425, 500)[j], 196, name, 12, SOFT)
    for j, arm in enumerate(ORDER):
        y0 = 237 + j*126
        label(36, y0+36, ARM[arm], left=True, bold=True)
        for k, tag in enumerate(LAYOUTS):
            y = y0+36*k
            label(175, y, LAYOUT[tag], 12, left=True)
            for price, x in ORIGIN.items():
                cell = data["by_price"][price]["arms"][arm]["layouts"][tag]
                counts = cell["counts"]
                n = counts["old"] + counts["other"]
                expensive = counts["other" if price == "stable" else "old"]
                # Sorted units show totals, never the order or identity of trials.
                for first, end, color in ((0, expensive, COSTLY), (expensive, n, CHEAP),
                                          (n, 32, INCOMPLETE)):
                    if end > first:
                        bar(x+8*first, y, 8*(end-first)-1, color)
                ax.vlines([x+8*u-.5 for u in range(1, 32)], y-9, y+9,
                          color="white", linewidth=.7, zorder=3)
                label(x+330, y, f"{expensive} / {n}" if n else GAP,
                      color=COSTLY if expensive else INK, bold=bool(expensive))
                label(x+425, y, counts["rejected"])
                label(x+500, y, cell["rejected_cost"])
        line(36, y0+99, WIDTH-36)
    heading(36, 627, "同一材料下，换布局后谁省钱？")
    label(520, 627, "只计两种布局在两种价格下都交付的经历。橙条向左表示多付，绿条向右表示少付。",
          12, SOFT, left=True)
    for x, name in ((36, "对照"), (158, "材料"), (269, "份数")):
        label(x, 675, name, 12, SOFT, left=x != 269)
    for price, x in ORIGIN.items():
        label(x+128, 675, PRICE[price], 13, bold=True)
        for dx, name, color in ((330, "多付", COSTLY), (425, "少付", CHEAP), (500, "净省", INK)):
            label(x+dx, 675, name, 12, color, bold=True)
    for j, start in enumerate(STARTS):
        y0 = 719+j*139
        label(36, y0+40, MOVE[start], left=True, bold=True)
        for k, arm in enumerate(ORDER):
            y = y0+40*k
            label(158, y, ARM[arm], 12, left=True)
            pair = paired_prices(data["stable_by_changed"][arm][start])
            label(269, y, pair.comparable)
            for i, price in enumerate(PRICES):
                x = ORIGIN[price]
                axis = x+128
                if pair.comparable:
                    line(x, y, x+256)
                    line(axis, y-13, axis, y+13, SOFT)
                    bar(axis, y, -4*pair.spent[i], COSTLY)
                    bar(axis, y, 4*pair.saved[i], CHEAP)
                label(x+330, y, pair.spent[i] if pair.comparable else GAP, color=COSTLY)
                label(x+425, y, pair.saved[i] if pair.comparable else GAP, color=CHEAP)
                label(x+500, y, _signed(pair.net(i)), bold=True)
        line(36, y0+109, WIDTH-36)

    heading(36, 1020, "改价时，两种材料的净省相差多少？")
    label(614, 1020, "这里改用自写与示范动作在两种布局下都交付的经历。净省差为自写减示范动作。",
          12, SOFT, left=True)
    label(36, 1066, "副本位置", 12, SOFT, left=True)
    row(("份数", "自写净省", "动作净省", "净省差", "正 / 反 / 平", "校正 p"), 1066, header=True)
    for i, start in enumerate(STARTS):
        y = 1109+40*i
        entry = checks["changed"][start]
        votes = entry["votes"]
        own, demo = (entry["net_saved"][key] for key in FOUR)
        n = 32 - entry["missing"]
        p = data["by_price"]["changed"]["gaps"][start]["effect"]["adjusted"]
        signs = " / ".join(str(votes[x]) for x in ("positive", "negative", "ties"))
        label(36, y, LAYOUT[start]+" → 在旁", left=True, bold=True)
        row((n, _signed(own), _signed(demo), _signed(own-demo if n else None),
             signs if n else GAP, _p(p)), y)
    label(36, 1195, "增加副本从无副本改为在旁，移动副本从在前改为在旁。净省 = 原布局费用 − 在旁费用。"
          "每侧最多 32 单。— 表示无可比交付或无可用统计量。", 12, SOFT, left=True)


def render(packet, *, synthetic):
    checks = validate(packet, synthetic=synthetic)
    import matplotlib as mpl
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from rigidity_benchmark.rollup_key_figure import _check_layout, _font

    with mpl.rc_context({"font.family": _font(), "axes.unicode_minus": False}):
        fig = Figure(figsize=(WIDTH/100, HEIGHT/100), dpi=110, facecolor="white")
        canvas = FigureCanvasAgg(fig)
        ax = fig.add_axes([0, 0, 1, 1], xlim=(0, WIDTH), ylim=(HEIGHT, 0))
        ax.set_axis_off()
        _draw(ax, packet["data"]["summary"], checks, synthetic)
        _check_layout(canvas, ax)
        buf = BytesIO()
        canvas.print_png(buf, metadata={"Software": "v68 anonymous chart"})
        return buf.getvalue()
