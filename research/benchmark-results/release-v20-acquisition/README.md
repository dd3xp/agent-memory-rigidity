# 第 20 轮｜旧任务做不完，问题出在工具说明吗？

## 已完成

[阅读中文报告](REPORT.zh-CN.md) · [查看逐项数据](analysis/decisions.csv) · [查看四组全部现场](figures/acquisition.pdf)

以下保留采样前的设计。已完成 64 次正式决策。原说明与两处都改的正确交付分别是 4/16 与 9/16，主比较双侧精确 p = 0.125。

[第 19 轮](../release-v19-selective/REPORT.zh-CN.md)中，8 份历史只有 2 份能拿去测记忆僵化。5 次旧任务把查目录的选择放进了最后一批动作，另有 6 次没有提交。若工具说明影响交付，研究者就可能只看到少数能适应这个界面的模型经历。本轮先检查这一点。

## 做一个只改两句话的实验

固定原来全部 16 个旧任务在查目录或跳过之后的现场。模型要交一份同时满足东、西两路要求的产品。把同一现场复制四份，保留历史事实、已作出的选择、预算和文件。最后一次决策仍只允许提交一批动作。第二个旧任务沿用第一个旧任务当时真实留下的事实，四个分支互不影响。

| 最后一次决策的说明 | 沿用原来的结尾 | 明说不会再有下一轮 |
| --- | --- | --- |
| 仍能看到先前的目录选项说明 | 原版 | 只说明结束时点 |
| 只说目录选择已结束 | 只说明当前阶段 | 两处都改 |

预先指定的比较是右下对左上。只认环境判定的正确交付。两组均在这次实验独立作答，旧分数不参加比较。还会看两处改动各自对应的非法动作、只读不交、交错和成本。16 个现场均取自前一轮，属于对方法的诊断。新的旧任务成绩不会写回第 19 轮。

## 无模型对照已发现一个限制

7 个现场查过当前目录，9 个跳过。固定每个现场的文件和历史，轮换当前的四种加工规则。在所有四种界面下，查过目录的 7 个现场都对应 **4 份不同的输入**。跳过的 9 个现场在同一界面内始终只有 **1 份完全相同的输入**，四套规则要求的答案却不同。脚本对 64 个环境分别试交四种加工顺序，256 次交付均只接受对应的一种。

举例说，代理先前按东、西两路都先更新再筛选的规则成功过。若这次跳过目录，继续沿用经验可能成功，也可能遇到东路已换规则的环境。两者可以给它逐字相同的观察。即便把工具讲清楚，仍然不能保证它知道现行规则。真实的旧任务中前后规则有联系，不能从这组反事实把实际正确率设为四分之一。

[预注册方案](../../protocols/acquisition-interface-v20.json) · [冻结顺序](plan.json) · [离线核验](qualification.json)

本页记录实验前的设计和离线检查。计划最多 64 次正式决定，不含追加的提示词试跑。模拟交付不计模型结果。

在仓库根目录复算，输出文件使用新路径。

```sh
python -B -m unittest tests.test_acquisition_interface
python -B -m rigidity_benchmark.acquisition_control research/benchmark-results/release-v20-acquisition/plan.json research/benchmark-results/release-v19-selective/learning.json interface-check.json
```

## 隔离复算

[分析代码](https://github.com/dd3xp/agent-memory-rigidity/tree/8d0511a6505baad1e1113d6e55d4591775cf88d8)使用 Python 3.12.9 和 Matplotlib 3.10.8。以下命令在仓库根目录运行，只读三份公开输入，并在临时目录中重建结果。不同的字体和绘图库版本可能改变图表字节。输入校验与输出哈希见 [reproduction.json](reproduction.json)。

```python
import hashlib, json, shutil, tempfile
from pathlib import Path
from rigidity_benchmark.acquisition_public import derive
from rigidity_benchmark.acquisition_figure import render

root = Path("research/benchmark-results/release-v20-acquisition")
record = json.loads((root / "reproduction.json").read_bytes())
with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp)
    for name, expected in record["inputs"].items():
        shutil.copyfile(root / name, folder / name)
        assert hashlib.sha256((folder / name).read_bytes()).hexdigest() == expected
    print(derive(folder, folder / "analysis"))
    render(folder, folder / "figures")
    for name, expected in record["outputs"].items():
        print(name, hashlib.sha256((folder / name).read_bytes()).hexdigest() == expected)
```

公开动作以文件编号、操作类别、配方编号表示。每条路径给出在剩余动作约束下到正确交付的最低增量成本，遇到拒绝即停止。路径中的真实目标由评测环境掌握，不能推断模型已知该目标。仅从结构化工具调用识别误选目录。脱敏后无法从公开数据重新检查原始模型文本和请求同一性，此部分使用私有封存件独立核验。
