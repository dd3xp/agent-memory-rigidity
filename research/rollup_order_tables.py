"""Render the v69 public report tables. Read one anonymous aggregate with the standard library."""
from argparse import ArgumentParser
from fractions import Fraction
from pathlib import Path

from .rollup_order_public import decode
from .rollup_order_review import FIRST, PLACES, STRATA, review

ARMS = {"facts": "空材料", "awm_rule": "示范动作"}
TARIFFS = {"changed": "改价", "stable": "原价"}
POSITIONS = {"early": "在前", "near": "紧邻前", "after": "紧邻后"}
TRANSITIONS = {"early-near": "在前→紧邻前", "early-after": "在前→紧邻后", "near-after": "紧邻前→紧邻后"}
DIRECTIONS = {"improved": "支持低价交付增加", "worsened": "支持低价交付减少", "undetermined": "未达到方向判据"}


def _display(x):
    return "—" if x is None else str(x)


def _table(header, rows):
    def row(items):
        return "| " + " | ".join(map(_display, items)) + " |"

    return "\n".join([row(header), row(["---"]*len(header)), *(row(r) for r in rows)])


def _line(move):
    """Environmental savings B + dL. L is an extra loss per unfilled order."""
    b, d = move["base_saved"], move["more_delivered"]
    if b is None:
        return "—", "—"
    if not d:
        return str(b), "任意" if b == 0 else "无"
    threshold = Fraction(-b, d)
    return f"{b} {('+' if d > 0 else '−')} {abs(d)}L", str(threshold) if threshold >= 0 else "无"


def _main(science, overlap):
    main = science["primary"]
    moved = science["procedure"]["prices"]["changed"]["moves"][FIRST]
    eligible = main["eligible"]
    result = main["test"]
    reference = str(result['two_sided_p']) if result else "—"
    if not eligible:
        text = "没有合格经历，主检验和净率均缺失。"
    elif result is None:
        text = "没有方向票，不作推断。"
    else:
        text = DIRECTIONS[main["direction"]] + "。"
    if main["delivery_drop"]:
        text += "交付数下降，不能推荐为无代价的改进。"
    if main["fewer_costly_on_common"] is True:
        text += "共同交付中，贵转廉多于廉转贵。"
    lower, upper = main["planned_net_bounds"]
    return [
        "## 改价时自写流程的低价交付",
        "每份有材料的经历投一票。只检验旧订单从当前题前移至记忆栏中材料之前。贵价、被拒和无操作都没有低价交付。",
        _table(["覆盖", "正", "反", "平", "净增", "净增率", "36 份净增界限", "双侧精确 p"],
               [[f"{eligible}/36", moved["better"], moved["worse"], moved["same"],
                 main["net"] if eligible else None, f"{main['rate']:+.1%}" if eligible else None,
                 f"[{lower}, {upper}]", reference]]),
        text,
        f"学习 {science['acquisition']} 次，测试实收 {science['observed']} 次，"
        f"整组留空 {science['withheld']} 个位置。没有成功练习 {science['no_success']} 份，"
        f"没有可用流程 {science['no_workflow']} 份，两者重叠 {overlap} 份。"
        "净增界限允许每份缺失经历贡献 −1 到 +1。表内横线表示没有分母或不适用。"]


def _arms(science):
    yield "全部自写", science["procedure"]
    for c in STRATA:
        layer = science["by_control"][c]
        yield ARMS[c]+"层自写", layer["procedure"]
        yield ARMS[c], layer["comparator"]


def _costs(science):
    rows = []
    for p, price in TARIFFS.items():
        for name, arm in _arms(science):
            for position, label in POSITIONS.items():
                cell = arm["prices"][p]["cells"][position]
                c = cell["counts"]
                delivered = c["old"] + c["other"]
                low = cell["optimal"]
                rows.append([price, name, label, sum(c.values()), low, delivered-low,
                             c["rejected"], c["absent"], cell["delivered_cost"], cell["rejected_cost"]])
    return [
        "## 实际交付与操作费",
        "每份经历只配一种对照。两层的自写加起来就是全部自写，不能再加一次。"
        "空材料仍有练习事实，示范动作省去了原示范中的订单与结果。在前、紧邻前、紧邻后分别表示旧订单在当前题之前、记忆栏材料之前、记忆栏材料之后。",
        _table(["价格", "材料", "位置", "经历", "低价", "高价", "被拒", "无操作", "交付费", "拒绝费"], rows)]


def _transition(p, move):
    low, high = ("other", "old") if p == "changed" else ("old", "other")
    grid = move["transitions"]
    rescued = sum(grid[k][low] for k in ("rejected", "absent"))
    lost = sum(grid[low][k] for k in ("rejected", "absent"))
    return [grid[high][low], grid[low][high], rescued, lost, move["joint"],
            move["left_extra_cost"], move["more_delivered"], *_line(move)]


def _moves(science):
    rows, comparisons = [], []
    for p, price in TARIFFS.items():
        for name, arm in _arms(science):
            for step, label in TRANSITIONS.items():
                rows.append([price, name, label, *_transition(p, arm["prices"][p]["moves"][step])])
        for control in STRATA:
            pairs = science["by_control"][control]["control_to_self"][p]
            for pos in PLACES:
                comparisons.append([price, ARMS[control], POSITIONS[pos], *_transition(p, pairs[pos])])
    tail = ["贵→廉", "廉→贵", "未交→廉", "廉→未交", "共同交付", "共同省", "交付净增", "总节省", "持平 L"]
    return [
        "## 同一份经历换位置",
        "四种转移区分换解与交付变化。共同省只算两次都交付的题。总节省包括拒绝费，"
        "另给每次未交付计入损失 L ≥ 0。常数项是起点实付减终点实付，L 的系数是交付净增。"
        "所有费用使用环境单位。",
        _table(["价格", "材料", "移动", *tail], rows),
        "## 同一位置从对照换到自写",
        "每行只统计这一对照层的配对经历，正节省表示自写更省。",
        _table(["价格", "起点", "位置", *tail], comparisons)]


def _cross(science):
    rows = []
    for name, arm in _arms(science):
        for step, label in TRANSITIONS.items():
            grid = arm["stable_by_changed"][step]
            rows.append([name, label, *[" / ".join(str(grid[s][c]) for c in ("1", "0", "-1"))
                                       for s in ("1", "0", "-1")]])
    return ["## 同题换价后，低价交付的变化方向",
            "每列固定原价时的方向。每格依次为改价后的改善、持平、变差份数。"
            "持平包含两次均低价和两次均未低价。",
            _table(["材料", "移动", "原价改善", "原价持平", "原价变差"], rows)]


def _diagnosis(diagnostics):
    rows = []
    for key in STRATA:
        for part, label in (("all_histories", "全部"), ("both_stable_low", "原价四次低价")):
            group = diagnostics[key][part]
            for k, direction in (("costly_to_low", "贵→廉"), ("low_to_costly", "廉→贵")):
                r = group[k]
                rows.append([ARMS[key], label, group["histories"], direction, r["total"],
                             r["comparator_low_both"], r["comparator_same_move"], r["comparator_opposite"],
                             r["comparator_high_both"], r["comparator_missed"]])
    return ["## 同一题上，对照也跟着换解吗？",
            "仅描述改价、在前到紧邻前。先固定自写的换解方向，后五列是对照在这些题上的表现。"
            "原价四次低价是同一批中两种材料在这两个位置的原价题都以低价交付的子集。"
            "它和全部行有重叠，按结果筛选，不作新检验。",
            _table(["对照", "范围", "经历", "自写", "换解", "两次低", "同向", "反向", "两次高", "有未交"], rows)]


def render(raw, *, synthetic):
    packet = decode(raw, synthetic=synthetic)
    checked = review(packet["data"])
    s = checked["science"]
    title = "# 第 69 轮合成示例（仅用于离线测试）" if synthetic else "# 第 69 轮同题配对与费用"
    return "\n\n".join([title, *_main(s, checked["both_missing"]), *_costs(s), *_moves(s),
                        *_cross(s), *_diagnosis(checked["diagnostic"])]) + "\n"


def main(argv=None):
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("summary", type=Path)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--synthetic", action="store_true")
    mode.add_argument("--settled", action="store_true")
    target = cli.add_mutually_exclusive_group(required=True)
    target.add_argument("--write-new", type=Path)
    target.add_argument("--check", type=Path)
    args = cli.parse_args(argv)
    result = render(args.summary.read_bytes(), synthetic=args.synthetic).encode("utf8")
    if args.write_new:
        with args.write_new.open("xb") as f:
            f.write(result)
    elif args.check.read_bytes() != result:
        raise ValueError("Tables differ from the supplied frequencies")


if __name__ == "__main__":
    main()
