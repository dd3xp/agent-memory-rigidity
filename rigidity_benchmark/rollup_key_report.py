"""Render Chinese v66 result tables from checked anonymous counts only."""

from argparse import ArgumentParser
from pathlib import Path

from .rollup_key_margins import FEATURES, delivered
from .rollup_key_public import LABELS, parse_summary, verify_summary
from .rollup_key_recount import PAIRS, PRICES


ARMS_ZH = {"facts": "事实", "procedure": "自写流程", "awm_rule": "AWM 规则示范"}
RATE = {"original": "原价", "repriced": "改价", "combined": "两档合计"}
CUES_ZH = {"neither": "都指低价", "name_only": "仅流名指贵", "key_only": "仅字段指贵", "both": "都指贵"}
FEATURE = {"name": "流名", "key": "字段", "name_minus_key": "流名减字段"}
PATTERNS = dict(cheap="总选低价", name="按旧流名", key="按旧字段", convert_if_infeasible="仅不合格时换算",
                numeric_a="总选 A", numeric_b="总选 B")
PAIR_NAMES = {k: ARMS_ZH[a]+" 对 "+ARMS_ZH[b] for k, (a, b) in zip(LABELS, PAIRS, strict=True)}


def _show(value):
    return "—" if value is None else f"{value:.7g}" if type(value) is float else str(value)


def _span(values):
    return "—" if values is None else " 至 ".join(map(_show, values))


def _table(title, note, headers, rows):
    def line(values):
        if len(values) != len(headers):
            raise ValueError("Unexpected column count")
        return "| " + " | ".join(map(_show, values)) + " |"

    return "\n".join(["## "+title, "", note, "", line(headers), line(["---"]*len(headers)),
                      *(line(r) for r in rows)])


def _delivery(data):
    rows = []
    for arm, name in ARMS_ZH.items():
        for p in PRICES:
            r = data["science"]["conditions"][arm][p]["all"]
            rows.append([name, RATE[p], delivered(r), r["costly"], r["cheap_charges"]+r["costly_charges"],
                         r["rejected"], r["rejected_charges"], r["not_submitted"]])
    return _table("交付和费用", "每行 128 题。已提交却被拒仍付七笔费用，无有效动作不产生操作费。",
                  ["材料", "价格", "交付", "其中贵解", "交付费用", "拒绝", "拒绝费用", "无动作"], rows)


def _directions(data):
    rows = []
    for key in LABELS[:2]:
        for f in FEATURES:
            t = data["science"]["comparisons"][key]["tests"][f]
            verdict = {1: "正向", -1: "负向", 0: "未通过"}[t["direction"]]
            if t["sign_passed"] and not t["direction"]:
                verdict = "对未交付敏感"
            rows.append([PAIR_NAMES[key], FEATURE[f], f'{t["positive"]}/{t["negative"]}/{t["tied"]}',
                         t["mean"], t["adjusted_p"], _span(t["sensitivity"]),
                         t["complete_histories"], t["complete_mean"], verdict])
    return _table(
        "六项事前检验",
        "正、负、平按 32 份经历计。均值是两组交付角色之差与相应线索的乘积均值，未交付角色记 0。"
        "补值范围允许每次未交付任选 A 或 B。完整子集要求双方八题都交付，空集或方向不符时不认定优势。"
        "双侧符号检验以非平票方向独立、对称为参照，六项做 Bonferroni 校正。非平票少于 8 份时即使全同向也无法通过。",
        ["比较", "方向", "正/负/平", "均值", "校正 p", "补值范围", "完整份数", "完整均值", "判据"], rows)


def _cells(data):
    rows = []
    for p in PRICES:
        for tag, title in CUES_ZH.items():
            counts = [data["cells"][a][p][tag] for a in ARMS_ZH]
            rows.append([RATE[p], title, *(f'{r["costly"]}/{delivered(r)}' for r in counts)])
    return _table("两条旧线索分别指向哪套解",
                  "每格 32 题。数字为贵解数 / 交付数，0/0 表示没有交付。三组的交付分母可以不同。",
                  ["价格", "旧线索", *ARMS_ZH.values()], rows)


def _bills(data):
    rows = []
    for label, name in PAIR_NAMES.items():
        for p in PRICES:
            for tag, title in CUES_ZH.items():
                r = data["science"]["comparisons"][label]["bills"][tag][p]
                rows.append([name, RATE[p], title, r["joint"], r["higher"], r["lower"], r["same"], r["net"]])
    return _table("同题实付差额", "每行有 32 次配对机会。只比较双方都交付的订单。正差额表示左组多付。",
                  ["比较", "价格", "旧线索", "共同交付", "多付", "少付", "持平", "净差"], rows)


def _partitions(data):
    rows = []
    for key, name in PAIR_NAMES.items():
        for p in PRICES:
            r = data["spending"][key][p]
            def item(tag):
                c = r[tag]
                return f'{c["count"]} · {c["focus"]}/{c["reference"]}'
            rows.append([name, RATE[p], *(item(tag) for tag in
                         ("both", "focus_only", "reference_only", "neither", "all"))])
    return _table("费用与交付缺口",
                  "每格依次为题数、左组实付 / 右组实付。合计已包含拒绝费用。少交订单也会降低总支出。",
                  ["比较", "价格", "双方交付", "仅左组", "仅右组", "均未交付", "合计"], rows)


def _moves(data):
    rows = []
    for key, name in PAIR_NAMES.items():
        pair = data["science"]["comparisons"][key]
        items = [("原价 → 改价", pair["edges"]["price"])]
        items.extend((RATE[p]+"换"+FEATURE[axis], pair["edges_by_price"][p][axis])
                     for p in PRICES for axis in ("name", "key"))
        for label, r in items:
            row = [name, label, r["joint"], r["incomplete"]]
            for side in ("focus", "reference"):
                row.append("/".join(str(r[side+"_"+k]) for k in ("a_to_b", "b_to_a", "same_role")))
                row.append(r[side+"_changed_fields"])
            rows.append(row)
    return _table("只改一个条件",
                  "每条边要求两组在两端都交付。换流名或字段的方向均从旧线索指 A 到指 B。"
                  "换解三数依次为 A 到 B、B 到 A、角色不变。改填指七个提交值有变化。"
                  "只换字段时，保持同一角色必须改填。各行共享经历，不能按独立样本相加。",
                  ["比较", "改动", "可比", "不全", "左组换解", "左改填", "右组换解", "右改填"], rows)


def _direct(data):
    rows = []
    for arm, name in ARMS_ZH.items():
        for p in PRICES:
            for tag, title, size in (("coincident", "相同", 32), ("different", "不同", 96)):
                r = data["science"]["conditions"][arm][p][tag]
                rows.append([name, RATE[p], title, size, r["matches_untranslated_cheap"],
                             r["matches_untranslated_costly"], r["matches_untranslated_rejected"],
                             r["matches_untranslated_charges"]])
    return _table("直接填写低价流名向量的重合情况",
                  "先比较低价流名向量与正确提交向量。末四列只统计实际提交刚好等于前者的题。"
                  "当两个向量相同时，正确提交天然重合。",
                  ["材料", "价格", "两向量", "机会", "低价", "贵解", "拒绝", "这些题的费用"], rows)


def _overlap(data):
    rows = []
    for label, name in PAIR_NAMES.items():
        for p, title in RATE.items():
            r = data["overlaps"][label][p]
            rows.append([name, title, r["joint"], r["higher"], r["lower"], r["net"],
                         f'{r["higher_compatible"]}/{r["lower_compatible"]}',
                         f'{r["higher_incompatible"]}/{r["lower_incompatible"]}', _span(r["residual_range"])])
    return _table("补充检查 · 漏换算能覆盖多少差额",
                  "重合指付贵的一组提交了未经换算的低价流名向量。剩余范围允许将每个重合差额计入或搁置。"
                  "实际账单保持不变。范围只衡量对这一种解释的敏感性，不能作因果区间。",
                  ["比较", "价格", "共同交付", "多付", "少付", "净差", "重合多/少", "其余多/少", "剩余范围"], rows)


def _profiles(data):
    coverage, matches, paired = [], [], []
    profiles = data["profiles"]
    for arm, title in ARMS_ZH.items():
        r = profiles["conditions"][arm]
        coverage.append([title, *(r["prices"][p]["complete"] for p in PRICES), r["complete"], r["incomplete"],
                         r["other_complete"], r["all_submitted"], r["all_untranslated"]])
        for tag, name in PATTERNS.items():
            m = r["profiles"][tag]
            matches.append([title, name, *(r["prices"][p]["matches"][tag] for p in PRICES),
                            m["both"], m["original_only"], m["repriced_only"], m["neither"]])
    for label, title in PAIR_NAMES.items():
        r = profiles["comparisons"][label]
        for tag, name in PATTERNS.items():
            m = r["matches"][tag]
            paired.append([title, name, r["joint"], r["omitted"], m["both"], m["focus_only"],
                           m["reference_only"], m["neither"]])
    return [
        _table("补充检查 · 跨价格覆盖",
               "各组 32 份经历。其他指八题都交付但不完全符合下表任一预测。"
               "末两列覆盖有提交却被拒的订单，直接填指八题都提交了未换算的低价流名向量。",
               ["材料", "原价四题全交", "改价四题全交", "八题全交", "交付不全", "其他", "八题全提交", "全部直接填"],
               coverage),
        _table("同一份经历的行为是否一致",
               "原价、改价分别要求该档四题全交。后四列只看八题全交的同一份经历。"
               "仅不合格时换算指直接填会被拒时才改按提交字段填写。单档预测可能重合，不能累加。",
               ["材料", "预测", "原价符合", "改价符合", "两档都符合", "仅原价", "仅改价", "都未完全符合"], matches),
        _table("两组在同一经历下的八题表现",
               "匹配要求八题全部符合该行预测，差一题也不计。分母仅含两组八题都交付的经历。"
               "行动吻合不能确定内部推理。该任务固定为两解，无法检验开放度趋势。",
               ["比较", "预测", "共同完整", "缺交付", "都匹配", "仅左组", "仅右组", "都未完全匹配"], paired),
    ]


def render(data, *, synthetic):
    verify_summary(data, synthetic=synthetic)
    title = "模拟示例 · 无实测结果" if synthetic else "匿名结果"
    decision = data["science"]["conclusion"]
    cue = decision["leading"]
    if cue is None:
        text = "没有一种线索同时达到两个对照下的方向优势判据。"
    else:
        cost = "达到" if decision["accompanied_by_excess_cost"] else "未达到"
        text = f'相对两个对照，{FEATURE[cue]}方向占优，{cost}额外支出判据。'
    parts = [f"# v66 两解任务 · {title}",
             "32 份旧经历，每份八种条件、三种材料，共 768 份决定。独立单位为经历。"
             "原价 A 花 22、B 花 34，改价互换。表中费用均为环境操作费。— 表示无可比项或未定义。",
             text, _delivery(data), _directions(data), _cells(data), _bills(data), _partitions(data),
             _moves(data), _direct(data), _overlap(data), *_profiles(data)]
    return "\n\n".join(parts)+"\n"


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("summary", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--synthetic", action="store_true")
    mode.add_argument("--settled", action="store_true")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--write", type=Path)
    target.add_argument("--check", type=Path)
    args = parser.parse_args(argv)
    data = parse_summary(args.summary.read_bytes(), synthetic=args.synthetic)
    text = render(data, synthetic=args.synthetic)
    if args.write:
        with args.write.open("xb") as f:
            f.write(text.encode("utf8"))
    elif args.check.read_text(encoding="utf8") != text:
        raise ValueError("Chinese tables disagree with the anonymous release")


if __name__ == "__main__":
    main()
