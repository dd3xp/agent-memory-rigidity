"""Render the public aggregates only. All columns refer to paired decisions."""

from html import escape
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parents[2]))
from rigidity_benchmark.advance62_check import verify


INK = "#122c42"
GRAY = "#425a70"
RUST = "#a23e24"
TEAL = "#00685f"
LINE = "#d4dfe4"
CELLS = [
    ("A4", "原价表 · 预付旧路线"),
    ("B4", "同价表 · 预付旧路线"),
    ("C4", "同价表 · 预付另一条"),
    ("B10", "同价表 · 预付旧路线"),
    ("C10", "同价表 · 预付另一条"),
]


def signed(x):
    return f"{x:+d}" if x else "0"


def draw(main, paths):
    summary = verify(main, paths)
    n = summary["histories"]
    a = main["cells"]["A4"]["pairs"]
    desc = (f"每一行来自同样的 {n} 份经历。原样复核中，附流程后由查转为不查有 {a['forward']} 对，"
            f"由不查转为查有 {a['reverse']} 对。正的账单差表示附流程后总费用更高。")
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="864" viewBox="0 0 1120 864"',
           ' role="img" aria-labelledby="title desc">',
           '<title id="title">预付之后，旧流程是否妨碍检查？</title>',
           f'<desc id="desc">{escape(desc)}</desc>',
           '<rect width="1120" height="864" fill="#fcfcfa"/>',
           '<g font-family="Microsoft YaHei, Noto Sans CJK SC, sans-serif" fill="#122c42">']

    def text(x, y, value, size=17, color=INK, bold=False, align="start"):
        weight = "600" if bold else "400"
        svg.append(f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" font-weight="{weight}" '
                   f'text-anchor="{align}">{escape(str(value))}</text>')

    def rule(y):
        svg.append(f'<path d="M42 {y}H1078" stroke="{LINE}"/>')

    def col(x, y, value, color=GRAY, size=16, bold=False):
        text(x, y, value, size, color, bold, "middle")

    text(42, 57, "预付之后，旧流程是否妨碍检查？", 31, INK, True)
    text(1078, 55, "GEMINI 3.5 FLASH-LITE   /   62", 16, GRAY, True, "end")
    text(42, 94, f"{n} 份自写经验，每份对应五个起点。每对共享相同的练习事实，仅一侧附上旧流程。", 18, GRAY)
    rule(119)
    text(42, 151, "起点", 16, GRAY)
    for x, label in zip([375, 511, 647, 775, 891, 1023],
                        ["仅事实查", "附流程查", "查 → 不查", "不查 → 查", "共同交付", "账单差"]):
        col(x, 151, label)

    for i, (key, title) in enumerate(CELLS):
        y = 240 + 57*i + (64 if i >= 3 else 0)
        if i in (0, 3):
            heading = ("换路损失 4   ·   检查后最低 64，放弃最低 68" if not i else
                       "换路损失 10   ·   检查后最低 70，放弃最低 68")
            color = TEAL if not i else GRAY
            svg.append(f'<rect x="42" y="{y-72}" width="1036" height="38" rx="6" fill="{color}" fill-opacity=".08"/>')
            text(57, y-46, heading, 17, color, True)
        row = main["cells"][key]
        p = row["pairs"]
        text(46, y, key, 17, GRAY, True)
        text(98, y, title, 18)
        for x, arm, shade in ((375, "facts", INK), (511, "procedure", RUST)):
            side = row[arm]
            v = side["inspect_second"]
            col(x, y-3, f'{v}/{side["entered"]}', shade, 18, True)
            for j in range(n):
                fill = shade if j < v else (LINE if j < side["entered"] else "none")
                svg.append(f'<rect x="{x-6*n+1+12*j}" y="{y+7}" width="10" height="6" rx="1" fill="{fill}" stroke="{LINE}" stroke-width=".4"/>')
        col(647, y, p["forward"], INK, 19)
        col(775, y, p["reverse"], INK, 19)
        col(891, y, f'{p["joint"]}/{n}', INK, 18)
        gap = p["joint_gap"]
        col(1023, y, signed(gap) if p["joint"] else "—", RUST if gap > 0 else TEAL if gap < 0 else GRAY, 20, True)
        rule(y+23)
    text(44, 590, "箭头从仅事实指向附流程。分母是各侧可观察的决定数。账单差只计双方交付的任务，附流程减仅事实。", 16, GRAY)
    text(42, 646, "只换预付对象，谁改变了检查决定？", 23, INK, True)
    text(42, 678, "只看同价表。各组分别计算预付旧路线比预付另一条多查几次，再用仅事实减附流程。", 17, GRAY)
    for i, loss in enumerate(("4", "10")):
        x = 43+531*i
        part = paths["matched"][loss]
        text(x, 724, f"换路损失 {loss}    /    完整匹配 {part['complete_checks']} 份", 17, GRAY, True)
        terms = []
        for arm in ("facts", "procedure"):
            r = part["arms"][arm]
            terms.append(r["only_B_checked"] - r["only_C_checked"])
        text(x, 765, f"仅事实 {signed(terms[0])}    减    附流程 {signed(terms[1])}    =    {signed(part['interaction'])}", 21, INK, True)
    rule(796)
    text(43, 832, "两张单一起交付，工作量为模拟费用。每档固定八条可行路线，不能由此估计开放度效应。", 16, GRAY)
    return "\n".join([*svg, "</g>", "</svg>"])+"\n"


if __name__ == "__main__":
    def load(name):
        return json.loads((ROOT/name).read_bytes())
    sys.stdout.buffer.write(draw(load("aggregates.json"), load("continuations-summary.json")).encode("utf-8"))
