"""Check the v69 result and draw only from the anonymous frequency tables."""
import argparse
from collections import Counter
from io import BytesIO
from itertools import product
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
from research.rollup_order_public import decode
from research.rollup_order_review import PLACES, STRATA, TRIPLES, review
from research.rollup_order_tables import render


def check(ok):
    if not ok:
        raise ValueError("Inconsistent v69 release")


def cells(arm, price):
    for position in PLACES:
        cell = arm["prices"][price]["cells"][position]
        c = cell["counts"]
        check(c["absent"] == c["unknown"] == 0)
        low = cell["optimal"]
        high = c["old"] + c["other"] - low
        yield low, high, c["rejected"], cell["delivered_cost"] + cell["rejected_cost"]


def audit(raw, order, tables):
    data = decode(raw, synthetic=False)["data"]
    checked = review(data)
    s = checked["science"]
    check(render(raw, synthetic=False) == tables)
    check((s["eligible"], s["observed"], s["withheld"]) == (36, 432, 0))
    check(s["primary"]["direction"] == "improved" and not s["primary"]["delivery_drop"])
    changed = list(cells(s["procedure"], "changed"))
    check(changed == [(27, 8, 1, 902), (35, 1, 0, 804), (34, 2, 0, 816)])
    check(list(cells(s["procedure"], "stable")) == [(36, 0, 0, 792)]*2 + [(35, 0, 1, 796)])
    ref = [(18, 0, 0, 396)]*3
    for label in STRATA:
        group = s["by_control"][label]
        expected = ref if label == "facts" else [ref[0], (16, 0, 2, 404), ref[2]]
        check(group["eligible"] == 18 and list(cells(group["comparator"], "changed")) == expected)
        for subset in ("all_histories", "both_stable_low"):
            item = checked["diagnostic"][label][subset]["costly_to_low"]
            check(item["total"] == item["comparator_low_both"] == 4)

    # Go back to the three-way histogram. Keep the three answers paired.
    hist = Counter()
    for item in data["layers"].values():
        hist.update(dict(zip(TRIPLES, item["procedure"]["changed"]["outcomes"], strict=True)))
    matrix = [[sum(hist[i, j, k] for k in "LHRN") for j in "LHR"] for i in "LHR"]
    check(matrix == [[26, 1, 0], [8, 0, 0], [1, 0, 0]])
    check(hist["H", "L", "L"] == 6)
    check(hist["H", "L", "H"] == 2)
    move = s["procedure"]["prices"]["changed"]["moves"]["early-near"]
    check((move["joint"], move["left_extra_cost"], move["base_saved"]) == (35, 84, 98))
    sign = Counter()
    for (i, j, _), count in hist.items():
        sign[int(j == "L") - int(i == "L")] += count
    votes = [sign[1], sign[-1], sign[0]]
    check(votes == [9, 1, 26])
    # This extra marginal is descriptive. It is not recoverable from hist alone.
    check(order == {"early_sent_first": [6, 1, 11], "near_sent_first": [3, 0, 15]})
    check(all(sum(v) == 18 and all(type(n) is int for n in v) for v in order.values()))
    check([sum(v) for v in zip(*order.values())] == votes)
    k = sign[1] + sign[-1]
    net = sign[1] - sign[-1]
    extreme = sum(abs(sum(v)) >= abs(net) for v in product((-1, 1), repeat=k))
    check(extreme == 22 and 2**k == 1024)
    check(extreme / 2**k == s["primary"]["test"]["two_sided_p"])
    return changed, matrix


def draw(changed, matrix, family):
    import matplotlib as mpl
    from matplotlib.figure import Figure
    from matplotlib import font_manager
    from matplotlib.patches import Rectangle
    from PIL import Image

    font_manager.findfont(family, fallback_to_default=False)
    ink, muted = "#122E40", "#435A69"
    low, high, refused = "#00675F", "#AB4908", "#674481"
    dpi = 200
    config = {"font.family": family, "text.color": ink, "text.usetex": False,
              "hatch.linewidth": .65, "figure.facecolor": "white", "savefig.transparent": False}
    with mpl.rc_context(config):
        fig = Figure(figsize=(10, 5.8), dpi=dpi)
        ax = fig.add_axes([0, 0, 1, 1], xlim=(0, 100), ylim=(0, 58))
        ax.set_axis_off()

        def label(x, y, word, size=11, color=ink, align="left", bold=False):
            ax.text(x, y, word, ha=align, va="center", fontsize=size, color=color,
                    fontweight="bold" if bold else "normal")

        def box(x, y, w, h, fill, hatch=None):
            ax.add_patch(Rectangle((x, y), w, h, facecolor=fill, hatch=hatch,
                                   linewidth=0, edgecolor="white"))

        label(3, 54.5, "改价后，把旧订单放到自写流程旁，低价交付增加", 17, bold=True)
        label(3, 50.7, "Gemini 3.5 Flash-Lite    /    36 份新经历，各自配对    /    两种合法解，费用 22 或 34", 10.5, muted)
        label(3, 46.2, "旧订单副本的位置", 10, muted)
        label(24, 46.2, "每行 36 单", 10, muted)
        for x, word, c in zip((70, 77, 84, 93), ("低价", "高价", "被拒", "总费用"),
                              (low, high, refused, ink), strict=True):
            label(x, 46.2, word, 10, c, "center", True)
        labels = ["当前订单之前", "紧挨流程之前", "紧挨流程之后"]
        for y, word, values in zip((42, 37.6, 33.2), labels, changed, strict=True):
            label(3, y, word)
            x = 24
            for count, color, hatch in zip(values[:3], (low, high, refused), (None, "///", "..."), strict=True):
                width = count * 41 / 36
                if count:
                    box(x, y-1.2, width, 2.4, color, hatch)
                x += width
            for x, val in zip((70, 77, 84, 93), values, strict=True):
                label(x, y, str(val), 12, align="center", bold=True)
        box(3, 29.9, 94, .09, "#BDCCD3")
        label(3, 27, "行看第一种摆法，列看第二种摆法", 11.5, bold=True)
        label(3, 23.4, "单位为单", 9.5, muted)
        for x, word in zip((18, 29, 40), ("低价", "高价", "被拒"), strict=True):
            label(x, 23.4, word, 9.5, muted, "center")
        for y, word, row, i in zip((19.3, 14.5, 9.7), ("低价", "高价", "被拒"), matrix, range(3), strict=True):
            label(3, y, word)
            for j, (x, count) in enumerate(zip((18, 29, 40), row, strict=True)):
                color, back = ink, "#EBF0F3"
                if count and i != j:
                    color, back = (low, "#D2EDE8") if j == 0 else (high, "#FBE3CD")
                label_color = color if count else muted
                box(x-5.25, y-2.13, 10.5, 4.26, back)
                label(x, y, str(count), 12, label_color, "center", bool(count))
        label(50, 26.9, "低价交付净增 8 单", 13, low, bold=True)
        label(50, 22.6, "8 单从高价换到低价，1 单从被拒到低价。", 10.5)
        label(50, 19.3, "1 单从低价换到高价，26 单保持低价。", 10.5)
        label(50, 14.5, "35 单两次都交付，合计少付 84。", 10.5)
        label(50, 11.2, "计入被拒订单的费用，总支出少 98。", 10.5)
        label(3, 4.1, "唯一预设检验比较前两行的低价交付。双侧精确符号检验 p = 0.0215。第三行仅作描述。", 10, muted)
        buf = BytesIO()
        fig.savefig(buf, format="png", dpi=dpi, facecolor="white")
        buf.seek(0)
        with Image.open(buf) as img:
            result = BytesIO()
            img.convert("RGB").save(result, format="PNG", dpi=(dpi, dpi))
            return result.getvalue()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_mutually_exclusive_group()
    modes.add_argument("--tables-only", action="store_true")
    modes.add_argument("--write-new", type=Path, metavar="FIGURE.png")
    cli.add_argument("--font", default="Microsoft YaHei")
    args = cli.parse_args()
    changed, matrix = audit((HERE / "summary.json").read_bytes(),
                            json.loads((HERE / "dispatch-order.json").read_bytes()),
                            (HERE / "TABLES.zh-CN.md").read_text(encoding="utf-8"))
    if not args.tables_only:
        figure = draw(changed, matrix, args.font)
        if args.write_new:
            with args.write_new.open("xb") as stream:
                stream.write(figure)
        else:
            from PIL import Image
            with Image.open(HERE / "CHOICES.png") as current, Image.open(BytesIO(figure)) as new:
                check(current.size == new.size and current.convert("RGB").tobytes() == new.tobytes())
    print("v69 verified", "tables" if args.tables_only else "tables and figure")


if __name__ == "__main__":
    main()
