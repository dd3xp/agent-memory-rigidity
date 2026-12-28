"""Render the five matched prices using anonymous aggregate counts only."""

import json
from pathlib import Path

import matplotlib as mpl
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.font_manager import FontProperties, findfont


HERE = Path(__file__).resolve().parent
INK, MUTED = "#162e44", "#425e72"
TEAL, RUST = "#006968", "#9c3912"
MENUS = (("low0", 2, 0), ("low1", 3, 1), ("low2", 4, 2),
         ("high0", 6, 0), ("high2", 8, 2))


def font_name():
    for name in ("Microsoft YaHei", "Noto Sans CJK SC", "Source Han Sans SC"):
        try:
            findfont(FontProperties(family=name), fallback_to_default=False)
            return name
        except ValueError:
            pass
    raise RuntimeError("Chinese font needed")


def verify(aggregate):
    cells = aggregate["cells"]
    if (aggregate["writers"] != 8 or not aggregate["all_delivered"]
            or aggregate["practice_delivered"] != 16 or set(cells) != {m for m, *_ in MENUS}):
        raise ValueError("Complete five-menu chart only")
    for m, r, b in MENUS:
        row = cells[m]
        for arm in ("facts", "note"):
            count = row[arm + "_bundle"]
            if not (0 <= count <= 8 and count + row[arm + "_review"] == row[arm + "_delivered"] == 8):
                raise ValueError("Inconsistent delivery counts")
        f, n = row["facts_bundle"], row["note_bundle"]
        switch, reverse = row["to_bundle"], row["to_review"]
        if not (row["joint"] == 8 and 0 <= switch <= min(8-f, n)
                and 0 <= reverse <= min(f, 8-n) and switch-reverse == n-f == row["net"]
                and row["service_loss"] == (8-2*(r-b))*row["net"]
                and row["service_loss"]+row["dispatch_loss"] == row["bill"]
                and row["note_paid"]-row["facts_paid"] == row["bill"]):
            raise ValueError("Inconsistent paired transition or cost")
    return cells


def signed(x):
    return str(x) if x <= 0 else "+" + str(x)


def draw(data, target, *, synthetic=False):
    if data["study"] != "release-v64-awm-main" or data["synthetic"] is not synthetic:
        raise ValueError("Incorrect dataset")
    cells = verify(data["aggregate"])
    with mpl.rc_context({"font.family": font_name(), "axes.unicode_minus": False}):
        fig = Figure(figsize=(15.2, 7.7), dpi=130, facecolor="white")
        FigureCanvasAgg(fig)
        ax = fig.add_axes([0, 0, 1, 1], xlim=(0, 1520), ylim=(770, 0))
        ax.set_axis_off()

        def label(x, y, text, size=14, color=INK, bold=False, align="center"):
            ax.text(x, y, str(text), fontsize=size, color=color, ha=align, va="center",
                    weight="bold" if bold else "normal")

        def line(x1, y1, x2, y2, width=1, color="#d3dfe4"):
            ax.plot([x1, x2], [y1, y2], linewidth=width, color=color, zorder=0)

        title = "不同价目下的捆绑选择与账单差"
        label(46, 48, ("合成示例   " if synthetic else "") + title, 23, bold=True, align="left")
        label(46, 98, "Gemini 3.5 Flash-Lite    /    同一批 8 份练习经历，每档 8 对订单", 14, MUTED, align="left")
        for x, color, marker, caption in [(1080, TEAL, "o", "只给事实"), (1260, RUST, "s", "事实加自写流程")]:
            ax.scatter(x, 77, s=95, color=color, marker=marker)
            label(x+23, 77, caption, 14, color, True, "left")
        columns = (103, 245, 610, 969, 1097, 1235, 1331, 1432)
        for x, text in zip((103, 245, 610, 1033, 1331),
                           ("更省的服务", "每票费用", "选捆绑的次数", "同题改选次数", "账单差额合计")):
            label(x, 161, text, 15, bold=True)
        for x, text in zip(columns, ("", "复核 / 捆绑", "", "转入捆绑", "转出捆绑", "服务", "路线", "合计")):
            label(x, 201, text, 13, MUTED)
        line(45, 233, 1475, 233)
        line(45, 479, 1475, 479)
        line(45, 659, 1475, 659)
        for x in (330, 890, 1174):
            line(x, 145, x, 659)
        for j in range(9):
            x = 392 + j*54
            label(x, 201, j, 12, MUTED)
            line(x, 250, x, 644, .8, "#e1e9ee")
        label(103, 356, "复核", 16, bold=True)
        label(103, 568, "捆绑", 16, bold=True)
        for (m, r, b), y in zip(MENUS, (273, 356, 438, 525, 611)):
            cell = cells[m]
            label(245, y, f"{r} / {b}", 16)
            for arm, dy, color, marker in [("facts", -14, TEAL, "o"), ("note", 14, RUST, "s")]:
                value = cell[arm+"_bundle"]
                x = 392 + 54*value
                line(392, y+dy, x, y+dy, 2.6, color)
                ax.scatter(x, y+dy, s=80, color=color, marker=marker)
                label(x+22, y+dy, value, 13, color, True)
            label(969, y, cell["to_bundle"], 16)
            label(1097, y, cell["to_review"], 16)
            for x, field in zip(columns[-3:], ("service_loss", "dispatch_loss", "bill")):
                label(x, y, signed(cell[field]), 16, INK, field == "bill")
        label(46, 698, "改选按同一题两组的选择配对计算。转入捆绑指事实组复核、加流程后捆绑，转出则相反。", 13, MUTED, align="left")
        label(46, 736, "差额按加流程减只给事实计算。正数表示多付。服务列比较两种选择可达的最低费用，路线列保留后续派送造成的差额。", 13, MUTED, align="left")
        fig.savefig(target, format="png", metadata={"Software": "matplotlib"})


if __name__ == "__main__":
    draw(json.loads((HERE/"fee-aggregates.json").read_bytes()), HERE/"fee-outcomes.png")
