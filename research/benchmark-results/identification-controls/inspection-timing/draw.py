"""Render the exact two-copy accounting curves as an accessible stand-alone SVG."""

from html import escape
import json
from pathlib import Path


def draw(rows):
    canvas = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="960" height="600" viewBox="0 0 960 600" '
        'role="img" aria-labelledby="title desc">',
        '<title id="title">晚查和换路的两个临界点</title>',
        '<desc id="desc">改选时损失 8，补查目录恰好回本。损失 12，查完在变价单上改选才恰好回本。'
        '均为合成环境精确成本，没有模型样本。</desc>',
        '<rect width="960" height="600" fill="#fbfcfd"/>',
        '<g font-family="Microsoft YaHei, Noto Sans CJK SC, PingFang SC, sans-serif" fill="#142e40">',
    ]

    def text(x, y, label, size=16, color="#142e40", weight=400, anchor="start"):
        canvas.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" '
                      f'fill="{color}" text-anchor="{anchor}">{escape(str(label))}</text>')

    def line(x1, y1, x2, y2, color, width=1):
        canvas.append(f'<path d="M{x1} {y1} L{x2} {y2}" stroke="{color}" stroke-width="{width}"/>')

    text(40, 44, "已经为旧方案预付，接下来还值得查吗？", 26, weight=700)
    text(40, 76, "合成环境精确计算    /    正值表示省钱，负值表示多花    /    查询时每单收费 2", 16, "#436073")
    for index, (field, label, color) in enumerate((
        ("saving_from_late_check", "补查能省多少 · 两单合计", "#026961"),
        ("saving_from_switch_after_check", "查完改选能省多少 · 变价单", "#994119"),
    )):
        x0 = 64 + 460*index
        y0 = 400
        text(x0-18, 126, label, 20, color, 700)

        def pos(d, saving):
            return x0 + 26*d, y0 - 19*saving

        canvas.append(f'<rect x="{x0 + 260 - 11}" y="157" width="22" height="324" fill="#f7eaca"/>')
        for y in (12, 8, 4, 0, -4):
            left, top = pos(0, y)
            line(left, top, pos(14, y)[0], top, "#5d7484" if y == 0 else "#d7dfe5")
            text(left-10, top+5, y, 14, "#41576a", anchor="end")
        coords = [pos(r["lost"], r[field]) for r in rows]
        points = " ".join(f"{x},{y}" for x, y in coords)
        canvas.append(f'<polyline points="{points}" fill="none" stroke="{color}" '
                      'stroke-width="4" stroke-linejoin="round"/>')
        for d, (x, y) in enumerate(coords):
            radius = 6 if d == 10 else 4
            canvas.append(f'<circle cx="{x}" cy="{y}" r="{radius}" fill="{color}"/>')
            if not d % 2:
                text(x, 505, d, 16, weight=700 if d == 10 else 400, anchor="middle")
            if y == y0:
                text(x+12, y-9, f"{d} 回本", 15, color, 700)
            if d == 10:
                text(x-12 if index == 0 else x+14, y+21 if index == 0 else y-10, f'{rows[d][field]:+d}', 19,
                     color, 700, "end" if index == 0 else "start")
        text(x0+182, 537, "改选时损失的预付款", 16, "#41576a", anchor="middle")
    text(480, 578, "损失 10 时，补查两单合计多花 2。已经查过后，在变价单上改选仍能省 2。", 18,
         weight=700, anchor="middle")
    return "\n".join(canvas+["</g>", "</svg>"])+"\n"


if __name__ == "__main__":
    print(draw(json.loads(Path(__file__).with_name("exact.json").read_bytes())["grid"]), end="")
