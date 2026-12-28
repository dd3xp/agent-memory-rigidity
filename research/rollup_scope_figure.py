"""Plot the two tariffs on one scale. Only checked, anonymous tables enter the figure."""

from io import BytesIO

from .rollup_scope_public import validate
from .rollup_scope_review import ARMS, LABELS, PRICES, STATES
from .rollup_scope_tables import ARM, GAP, OUTCOME, PRICE, TAG, _signed


INK, MUTED, HAIR = "#162F40", "#435C6D", "#CCD9E0"
COLORS = ("#244E83", "#077767", "#AA411B", "#626673", "#89558C")
WIDTH, HEIGHT = 1440, 988
PANELS = (278, 863)


def _draw(ax, summary, bills, synthetic):
    from matplotlib.patches import Rectangle

    def text(x, y, value, size=13, color=INK, *, left=False, bold=False):
        ax.text(x, y, str(value), ha="left" if left else "center", va="center", color=color,
                fontsize=size, weight="bold" if bold else "normal")

    def rule(x1, y1, x2, y2):
        ax.plot([x1, x2], [y1, y2], color=HAIR, lw=.9, zorder=1)

    def bar(x, y, width, color):
        if width:
            ax.add_patch(Rectangle((x, y-9), width, 18, facecolor=color, edgecolor="none",
                                   gid="count", zorder=2))

    text(32, 44, "给同一份记忆换个标签，选择会变吗？", 22, left=True, bold=True)
    text(1248, 44, "合成测试  /  非实测" if synthetic else "v67  /  两解订单",
         14, COLORS[2] if synthetic else MUTED, bold=True)
    text(32, 91, "每行对应同一批 32 份经历。旧解在原价时更便宜，改价后更贵。"
         "被拒的提交仍有操作费。", color=MUTED, left=True)
    rule(32, 121, WIDTH-32, 121)
    text(32, 157, "各组如何交付", 16, left=True, bold=True)
    text(32, 201, "材料", 12, MUTED, left=True)
    text(177, 201, "分类", 12, MUTED, left=True)
    for price, start in zip(PRICES, PANELS, strict=True):
        costs = "旧解 22   /   另一解 34" if price == "stable" else "旧解 34   /   另一解 22"
        text(start, 157, PRICE[price] + "     " + costs, 15, left=True, bold=True)
        for unit in range(0, 33, 8):
            text(start+8*unit, 201, unit, 11, MUTED)
            rule(start+8*unit, 218, start+8*unit, 594)
        for j, label in enumerate(OUTCOME):
            text(start+303+54*j, 201, label, 11, COLORS[j], bold=True)

    for i, arm in enumerate(ARMS):
        base = 244 + 130*i
        text(32, base+37, ARM[arm], 13, left=True, bold=True)
        for k, tag in enumerate(LABELS):
            y = base + 37*k
            text(177, y, TAG[tag], 12, left=True)
            for price, start in zip(PRICES, PANELS, strict=True):
                cell = summary["by_price"][price]["arms"][arm]["labels"][tag]
                x = start
                for j, key in enumerate(STATES):
                    n = cell["counts"][key]
                    bar(x, y, n*8, COLORS[j])
                    text(start+303+54*j, y, n, 12, COLORS[j] if n else MUTED, bold=n > 0)
                    x += n*8
        if i < len(ARMS)-1:
            rule(32, base+102, WIDTH-32, base+102)

    rule(32, 608, WIDTH-32, 608)
    text(32, 648, "从旧案例改为候选方法", 15, left=True, bold=True)
    for price, start in zip(PRICES, PANELS, strict=True):
        text(start, 648, PRICE[price] + "    同一题的操作费变化", 15, left=True, bold=True)
        for offset, title, color in ((34, "共同交付", MUTED), (108, "少付", COLORS[1]),
                                     (410, "多付", COLORS[2]), (503, "净差", MUTED)):
            text(start+offset, 695, title, 12, color, bold=True)
        text(start+259, 695, "0", 11, MUTED)

    for i, arm in enumerate(ARMS):
        y = 739 + 46*i
        text(32, y, ARM[arm], 13, left=True, bold=True)
        for price, start in zip(PRICES, PANELS, strict=True):
            b = bills[price][arm+"_method_minus_record"]
            axis = start+259
            text(start+34, y, b["joint"])
            text(start+503, y, _signed(b["net"]), bold=True)
            if b["joint"]:
                rule(axis-120, y, axis+120, y)
                rule(axis, y-14, axis, y+14)
                bar(axis, y, -3.75*b["less"], COLORS[1])
                bar(axis, y, 3.75*b["more"], COLORS[2])
            text(start+108, y, b["less"] if b["joint"] else GAP, color=COLORS[1], bold=True)
            text(start+410, y, b["more"] if b["joint"] else GAP, color=COLORS[2], bold=True)

    rule(32, 866, WIDTH-32, 866)
    text(32, 905, "下半部分只比较两种标签都交付的订单。左侧少付、右侧多付，每侧最多 32 单。"
         "同价订单不画条形。— 表示没有可比订单。", 12, MUTED, left=True)
    text(32, 947, "净差 = 12 ×（多付单数 − 少付单数）。正数表示标为候选方法后花得更多。"
         "拒绝费用和相对事实组的配对检验另见表格。", 12, MUTED, left=True)


def render(packet, *, synthetic):
    checked = validate(packet, synthetic=synthetic)
    import matplotlib as mpl
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from rigidity_benchmark.rollup_key_figure import _check_layout, _font

    with mpl.rc_context({"font.family": _font(), "axes.unicode_minus": False}):
        fig = Figure(figsize=(WIDTH/100, HEIGHT/100), dpi=110, facecolor="white")
        canvas = FigureCanvasAgg(fig)
        ax = fig.add_axes([0, 0, 1, 1], xlim=(0, WIDTH), ylim=(HEIGHT, 0))
        ax.set_axis_off()
        _draw(ax, packet["data"]["summary"], checked["bills"], synthetic)
        _check_layout(canvas, ax)
        out = BytesIO()
        canvas.print_png(out, metadata={"Software": "v67 anonymous chart"})
        return out.getvalue()
