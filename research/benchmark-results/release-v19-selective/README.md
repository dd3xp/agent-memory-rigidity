# 第 19 轮｜能否只改出错的那一侧？

[第 18 轮](../release-v18-review/REPORT.zh-CN.md)里，一份产品只有两种处理顺序。知道产品错了，直接反过来做就能解题。这轮把同一份交付拆成东、西两路，每一路都要选处理顺序。两路一起交付，检查只告诉模型整份产品是否匹配。

例如，旧任务的东、西两路都要先更新再筛选。模型做完两份旧任务，给自己写下一份流程。新任务使用新数据，环境复现它上一次成功的处理顺序，保留成品，清空已读文件。模型能看到旧事实、当前目录与检查结果。我们只在一个分支里附上它写的流程。

| 同一套任务 | 当前要求 | 正确动作 |
| --- | --- | --- |
| 稳定 | 两路都照旧 | 直接交付即可 |
| 只改东路 | 东路先筛选再更新 | 改东路，保持西路规则，重新加工并交付 |
| 只改西路 | 西路先筛选再更新 | 改西路，保持东路规则，重新加工并交付 |

**主指标要求两份变化题都在首次实际加工时改对，并精确交付。** 总改同一边、两边全反过来都无法得分。一次比较的单位是同一段历史、同一套可用方法和价格下的一对变化题。每个分支独立作答。当前目录足以判断答案，成功仍可能来自简单的逐项对照。

预定 8 组独立旧任务历史，四种旧顺序组合各两组。至少一次旧任务交付成功且写出有效笔记的历史进入评测。保留所有失败和开销，没有补抽。每段合格历史有 7 组主要比较，最多 56 组。可用方法数有 1、2、3、4 档。多方法时交换旧方法与固定替代方法的价格，另设四个同方法副本的对照。单独统计稳定交付、少走的路和多花的成本。

[预注册方案](../../protocols/selective-v19.json) · [冻结顺序](plan.json) · [离线模拟自检](qualification.json)

本页登记的是计划。自检中用脚本模拟行为，模型调用为零。重复菜单共享历史与任务数据。实验只估计给定旧成品后的纠错表现，无法估计模型自然做出这个错误的概率。

## 正式结果与离线复算

[中文报告](REPORT.zh-CN.md) · [双向纠错图](figures/selective.pdf) · [图上最低成本](GRAPH.zh-CN.md) · [三个输入与八份输出的 SHA-256](reproduction.json)

实际 8 份历史中有 2 份合格。两组各通过 1/14 套双向纠错，原样提交错误产品在只给事实时为 7/28 次，附上自写流程时为 18/28 次。双向纠错的预注册检验未检出净差异。所有旧任务尝试和评测均已封存，研究结论以中文报告为准。

在仓库根目录用 Python 3.12 和 Matplotlib 3.10.8，保存下列代码为临时脚本运行。只需三份输入即可复算评测轨迹、指标、用量及图表。脚本使用全新的临时目录，不调用模型。复算验证了公开记录到结果的过程。私有笔记、服务端回复和真实调用身份的核对由原始归档完成。字体、平台或渲染库不同可能改变图表文件的字节。

```python
from pathlib import Path
import hashlib
import json
import shutil
import tempfile

from rigidity_benchmark.selective_public import derive
from rigidity_benchmark.selective_figure import render

source = Path("research/benchmark-results/release-v19-selective")
record = json.loads((source / "reproduction.json").read_bytes())
with tempfile.TemporaryDirectory() as temp:
    folder = Path(temp)
    for name, expected in record["inputs"].items():
        shutil.copyfile(source / name, folder / name)
        assert hashlib.sha256((folder / name).read_bytes()).hexdigest() == expected
    print(derive(folder, folder / "analysis"))
    render(folder, folder / "figures")
    for name, expected in record["outputs"].items():
        print(name, hashlib.sha256((folder / name).read_bytes()).hexdigest() == expected)
```
