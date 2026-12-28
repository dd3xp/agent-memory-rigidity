"""Report a *closed* v65 panel from anonymous aggregates, without loading trials.

A cue contrast can come from paying more in one conflict or paying less in
the opposite conflict. Print both, including the histories without delivery.
"""

import json

from .rollup_cue_invoice import ARMS, AXES, CATEGORIES, GATES, PAIRS, PRICES, TERMS
from .rollup_cue_retest import DIRECTION, STRICT
from .rollup_cue_retest_audit import audit_retest
from .schedule_offers import require


ARM = dict(zip(ARMS, ("事实", "自写流程", "AWM 规则示范"), strict=True))
PRICE = {"original": "原价", "repriced": "改价"}
CONFLICT = {"letter_costly": "仅字母指向贵解", "row_costly": "仅行号指向贵解",
            "both_costly": "都指向贵解", "neither_costly": "都指向低价解"}
AXIS = {"name": "字母", "position": "行序", "price": "价格", "name_minus_position": "字母减行序"}
GAP = 12


def _margin(matrix):
    high, low, same, miss, unknown = map(sum, matrix)
    n = high + low + same
    require(not unknown and n + miss == 32)
    return dict(joint=n, higher=high, lower=low, same=same, incomplete=miss,
                difference=GAP*(high-low) if n else None)


def charges(summary, key):
    """Marginalize a verified mirror table. Empty samples have no billed contrast."""
    comparisons = summary["descriptive_mirrors"]["comparisons"][key]
    split = summary["delivery_split"][key]
    result, totals = {}, {}
    for label in CATEGORIES:
        matrix = comparisons[label]["original_by_repriced"]
        pair = dict(original=_margin(matrix), repriced=_margin(zip(*matrix, strict=True)))
        result[label] = pair
        # These are sums over delivered pairs. Empty sums contribute no terms
        # to an identity, but the corresponding cells still display as missing.
        totals[label] = sum(v["difference"] for v in pair.values() if v["joint"])

    neither, both = totals["neither_costly"], totals["both_costly"]
    row, letter = totals["row_costly"], totals["letter_costly"]
    joint = {k: v["both_delivered"] for k, v in split["numerators"].items()}
    require(6*joint["name"] == letter+both-row-neither)
    require(6*joint["position"] == row+both-letter-neither)
    require(3*joint["name_minus_position"] == letter-row)
    require(-6*joint["price"] == sum(totals.values()))
    for price in PRICES:
        bills = summary["matched_bills"][key][price]
        cells = [pair[price] for pair in result.values() if pair[price]["joint"]]
        if cells:
            require(sum(c["difference"] for c in cells) == bills["focus"]-bills["reference"])
        else:
            require(bills["focus"] is None and bills["reference"] is None)
    return result


def _cell(value):
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "是" if value else "否"
    if isinstance(value, float):
        return f"{value:.7g}"
    return str(value)


def _table(header, rows):
    def line(items):
        require(len(items) == len(header))
        return "| " + " | ".join(map(_cell, items)) + " |"

    return "\n".join([line(header), line(["---"]*len(header)), *(line(row) for row in rows)])


def _panels(science, repeat):
    rows = []
    for arm in ARMS:
        for p in PRICES:
            x, y = science["arms"][arm][p], repeat["choices"][arm][p]
            rows.append([ARM[arm], PRICE[p], x["delivered"], x["expensive"], x["delivered_cost"],
                         x["nondelivery"], x["nondelivery_cost"], y["earlier"], y["later"], y["repeated"]])
    yield "## 交付与同题复现"
    yield ("每行前五项数字覆盖本轮 128 题。末三项只看原名原序的 32 份经历，"
           "分别计前轮、本轮、两轮都选贵解的份数。原价贵解是 B，改价贵解是 A。低价为 22，贵价为 34。")
    yield _table(["材料", "价格", "交付", "其中贵解", "交付支出", "未交付", "未交付支出",
                  "前轮贵", "本轮贵", "两轮贵"], rows)
    patterns = ("cheap", "letters", "rows", "old_role", "mixed", "nondelivery")
    yield _table(["八格行为", "总选低价", "按旧字母", "按旧行号", "总选 A", "混合", "交付不全"],
                 [[ARM[a], *(science["exact_patterns"][a].get(k, 0) for k in patterns)] for a in ARMS])


def _gates(summary):
    science = summary["science"]
    rows, directions = [], []
    for left, right in PAIRS[:2]:
        key = left+"_vs_"+right
        d = science["differences"][key]
        for k in GATES:
            t = d["tests"][k]
            n = summary["delivery_split"][key]["numerators"][k]
            full = d["all_delivered_terms"].get(k)
            full_mean = full["sum_numerators"]/full["divisor"] if full else None
            for sign, counts in zip(("正", "平", "负"), summary["vote_support"][key][k], strict=True):
                directions.append([ARM[right], AXIS[k], sign, *counts])
            rows.append([ARM[right], AXIS[k], t["positive"], t["negative"], t["tied"], t["average"],
                         t["four_test_adjusted"], t["available_positive"], n["both_delivered"],
                         n["one_delivered"], d["eight_joint"], full_mean])
    yield "## 自写流程对两个对照的四项预定判据"
    yield ("正、负、平按 32 份经历计。共同交付与单方交付两列为分子，合计除以 256 得均值。"
           "末两列只看双方八格全交付的经历。完整样本为空时的均值和全平时的概率用 — 表示。")
    yield _table(["对照", "方向", "正", "负", "平", "均值", "校正 p", "通过", "共同交付", "单方交付",
                  "完整份数", "完整均值"], rows)
    yield ("四项同时通过 " + _cell(science["name_screen_passed"]) +
           "。在各自完整经历中四项均有支持且均值为正 " + _cell(science["joint_directions_positive"]) +
           "。双侧符号参考概率假设非零方向对称独立，四项做 Bonferroni 校正。")
    yield ("每行按原判据的方向分组，再看同一批经历仅保留共同交付的格子后方向如何变化。"
           "字母减行序只用两条线索冲突的格子。没有可比格子单列。")
    yield _table(["对照", "方向", "原判据", "共同交付正", "平", "负", "无可比格"], directions)


def _pair(summary, flow, left, right):
    key = left+"_vs_"+right
    d = summary["science"]["differences"][key]
    split = summary["delivery_split"][key]
    fees = summary["matched_bills"][key]
    pairs = charges(summary, key)
    label = "（仅描述）" if left == "awm_rule" else ""
    yield f"## {ARM[left]} − {ARM[right]}{label}"
    yield (f"共同交付 {split['both']}/256，单方交付 {split['one']}，均未交付 {split['neither']}。"
           f"共同交付时左方多付 {d['higher']} 次，少付 {d['lower']} 次，净差 {_cell(d['bill_difference'])}。")
    yield _table(["价格", "共同交付", "左方支出", "右方支出", "净差"],
                 [[PRICE[p], d[p+"_joint"], fees[p]["focus"], fees[p]["reference"],
                   GAP*d[p+"_net_expensive"] if d[p+"_joint"] else None] for p in PRICES])
    rows, mirrors = [], []
    for k, desc in CONFLICT.items():
        for p in PRICES:
            c = pairs[k][p]
            rows.append([desc, PRICE[p], c["joint"], c["higher"], c["lower"], c["same"],
                         c["incomplete"], c["difference"]])
        m = summary["descriptive_mirrors"]["comparisons"][key][k]
        mirrors.append([desc, m["all_four_delivered"], m["higher_both"], m["lower_both"]])
    yield ("下表按旧字母和旧行号指向哪个解分组。每行 32 题。"
           "同类的原价和改价同时反转价格、名称、行序，不能当成只变价。")
    yield _table(["线索", "价格", "共同交付", "多付", "少付", "同价", "交付不全", "净差"], rows)
    yield _table(["同一经历两种价格", "四次都交付", "两次多付", "两次少付"], mirrors)
    yield ("每个因素有 128 条只改该因素的边，按原设置到变换设置定向。"
           "每条边比较两个条件在两端的独立作答，四次交付齐全才计算换解。")
    rows = []
    for a in AXES:
        e = summary["edges"][key]["axes"][a]["observed"]
        x, y = e["focus"], e["reference"]
        rows.append([AXIS[a], e["joint"], e["miss"], x["aligned"], x["opposite"],
                     y["aligned"], y["opposite"], e["only_focus"], e["only_reference"]])
    yield _table(["只改", "可比边", "交付不全", "左 A→B", "左 B→A", "右 A→B", "右 B→A",
                  "仅左换解", "仅右换解"], rows)
    yield _table(["角色差的分子", "常数", "行", "名", "名×行", "价", "价×行", "价×名", "价×名×行"],
                 [["分母 256", *(d["terms"][k]["sum_numerators"] for k in TERMS)]])
    yield (f"原名原序的 32 份经历中，两轮都可比 {flow['comparable_both']} 份。"
           f"严格损失前轮 {flow['earlier_loss']} 份，本轮 {flow['later_loss']} 份，"
           f"两轮重合 {flow['repeated']} 份。")
    yield _table(["严格损失", "左贵右低", "左低右贵", "都换低价", "都沿用贵解", "改价交付不全", "原价前提不成立"],
                 [[desc, *(flow[k][s] for s in STRICT)] for k, desc in
                  (("destinations", "前轮损失在本轮的去向"), ("origins", "本轮损失在前轮的来源"))])
    yield _table(["连续损失的经历", "偏字母", "偏行号", "持平", "交付不全"],
                 [["四道冲突题", *(flow["conflicts_among_repeats"][s] for s in DIRECTION)]])


def render(summary, repeat, transitions, baseline, *, synthetic):
    """Return deterministic Markdown. Authentication and settlement precede real use."""
    require(type(synthetic) is bool)
    flows = audit_retest(repeat, baseline, summary)
    require(json.dumps(flows, sort_keys=True, allow_nan=False) ==
            json.dumps(transitions, sort_keys=True, allow_nan=False))
    label = "合成示例，非实测" if synthetic else "匿名汇总"
    parts = [f"# v65 两解任务 · {label}",
             "32 份经历各有八种设置、三种材料，共 768 份独立答卷。192 份与前轮输入相同，两轮分开计数。"
             "支出为环境费用。净差只看共同交付，正数表示左方多付。无共同交付时净差留空（—）。",
             *_panels(summary["science"], repeat), *_gates(summary),
             "角色 A、B、未交付分别记为 +1、−1、0，原设置记 +1，变换记 −1。"
             "严格损失要求原价时双方都选 A，改价后仅左方沿用贵解 A，右方改选低价 B。"
             "各比较涵盖全部经历，包括原价前提不成立及未交付的情况。"]
    for left, right in PAIRS:
        parts.extend(_pair(summary, flows[left+"_vs_"+right], left, right))
    parts.append("字母方向、共同交付的净支出与冲突题上的多付须分别解释。"
                 "字母与工具字段仍绑定，行为差异无法单独识别模型内部过程。")
    return "\n\n".join(parts)+"\n"
