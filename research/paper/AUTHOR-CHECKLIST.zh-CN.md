# IJCAI 2027 主会作者核对单

[13 项研究的结论、分母和反例](EVIDENCE-GUIDE.zh-CN.md) · [同一路径上的加工参数](../benchmark-results/identification-controls/opposed-workflows/README.zh-CN.md)

2026 年 12 月 26 日核对。供研究团队准备材料使用。所有内容都须经作者独立核查。这里的文字、仓库内的英文研究记录和旧阅读版均有 AI 生成内容，不得用作投稿初稿，也不能从中改写出投稿正文。

## 作者需要独立完成的工作

| 截止时间（AoE） | 对应 UTC | 事项 |
| --- | --- | --- |
| 2027-01-04 23:59 | 01-05 11:59 | 提交题目、作者名单、联系方式和实质性摘要。不能提交占位摘要。此后题目与摘要只能小改。|
| 2027-01-11 23:59 | 01-12 11:59 | 正文与附录截止。全体作者完成注册、资料及 ORCID 验证，确定作者名单。指定符合条件的互审人或申请豁免。|

以[主会通知](https://2027.ijcai.org/ijcai-2027-call-for-papers-main-track/)和[提交步骤](https://2027.ijcai.org/ijcai-2027-submission-process/)为准。上表记录的是计划期限。本项目没有代理注册或提交。

- 使用[官方作者包](https://ijcai.org/authors_kit/)中的空白模板。模板建议摘要不超过 200 个英文词。正文含图表不超过 7 页，另有最多 2 页参考文献，总计不超过 9 页。补充材料采用 PDF 或 ZIP，最多 50 MB。
- 按[生成式 AI 政策](https://ijcai.org/generative_ai_policy/)，作者从空白文档开始自行撰写，包括摘要。润色仅处理作者已经写好的文字。每条参考文献都须由作者对照原文复查。
- 将 AI 辅助的实验、数学结果与分析逐项标注。作者另写 Use of AI 声明，列工具、工作范围和自己做过的验证，放在正文或参考文献页。该声明在最终版保留。下表是核查清单，不能代替作者的实际验证或声明。
- 表示原始观察或实验数据的图像不得用 AI 生成或修改。已有辅助绘图仅供内部分析。作者自行从核实后的数据制图，并保留来源。
- 双盲检查应覆盖正文、补充材料、源代码、文件名、链接、路径和 PDF 元数据。去掉作者、机构、致谢与贡献声明。现在的公开项目及阅读版不应直接当匿名材料提交。

## 数据入口

[主线四问与离线复算](WORKFLOW-EVIDENCE.zh-CN.md)给出 v64 主实验和 v69 独立验证的统一入口。3.1 使用三段合计，保留两处未知。

### 早期研究

[汇总复算程序与边界](NUMERICAL-REVIEW.zh-CN.md)包含分配检验、共用对照、缺失范围和定价分层。作者应在独立空目录运行一次，另核对原始经验来源。公开过的数字仍有被搜索匹配的可能。

下列文件由 `python -B -m research.paper.author_data` 在仓库根目录离线复核。这 7 份文件截止于 v45。后续的 [v46 三组对照](../benchmark-results/release-v46-history-exchange/REPORT.zh-CN.md)单独列示。用 `python -B -m research.paper.exchange_tables` 从[匿名计数](../benchmark-results/release-v46-history-exchange/counts.json)复算。[原价与改价分层](../benchmark-results/release-v46-history-exchange/contrast.json)和[预登记](../protocols/history-exchange-v46.json)须一起核对。核对[复现指南](https://2027.ijcai.org/reproducibility/)时请区分可由公开数据重算的结果和仍依赖私有原始回执的内容。

| 数据 | 核查重点 |
| --- | --- |
| [逐组交付](author-data/delivery.csv) | 四格为同时成功、仅左、仅右、均未成功。对照组可能复用，不能把不同行相加。 |
| [具体行为](author-data/effects.csv) | 前两行每个场景有两次不同历史的暴露。64 次暴露对应 32 个随机化场景。净差来自前两列计数，精确检验按随机化单位做。第三种合同只入选一组作者。 |
| [改价](author-data/reversal.csv) | 交付、选最省解、选旧解、共同交付的价差各有分母。费用为任务内部单位。试点与未完成的复现各算各的。 |
| [缺失范围](author-data/partial.csv) | 全部、按宽度的净差和价差可达范围。每个端点是假设补齐后的值。未观察到的决策不能填作错误或零成本。 |
| [读取成本](author-data/reads.csv) | 实际先读的频率、给定起点后的改道和共同交付的字节差。剩余差等于完成原路线所需字节减去最省的重启所需字节。 |
| [参考文献](author-data/references.csv) | 各条目的版本链接和核查位置。初始状态均为待作者核查。请在个人副本记录独立核查。 |
| [输入清单](author-data/sources.json) | 16 项公开输入与导出文件校验值，以及遮挡处理顺序的离线诊断。原始笔记、服务回复和私有审计记录不在其中。 |

补充检查[适用和过期角色的相交](../benchmark-results/identification-controls/validity-roles/README.zh-CN.md)时，先核对无流程参照有没有提供两个方向的机会。它需要仓库既有的公开作答分类，未放入只含汇总的复算包。

再核对[同题反转与跨题反转](../benchmark-results/identification-controls/tariff-roles/README.zh-CN.md)。第 45 轮未完成，须同时展示缺失范围与完整配对。不要把无获益机会写成有机会但未获益。第 46 轮两组共用无流程决定，价格对调时固定写作者身份。

对照[九组来源与查目录后的选择](../benchmark-results/identification-controls/acquisition-roles/README.zh-CN.md)。跨代测试只用了原八份中的四份。按模型代际、对照内容和新题设计分开核对。检查两次真实请求与固定前缀的对应关系，避免重复计算相同输入。把初始总价和拿到目录后的剩余价分开。

[配对扩展复算包](NUMERICAL-REVIEW.zh-CN.md)将可由单独价格总数推出的范围和需要私有连接的观察分别列出。第 44 轮的两例同题反转不能仅从完成率、旧解总数或两组价格推出。送审前须核查可识别性和 AI 辅助范围。

[九组研究的样本复用与检验单位](../benchmark-results/identification-controls/evidence-units/README.zh-CN.md)单独复算。第 40 和 41 轮共用 8 份历史。请核对为什么各有 12 次旧解错误，却只有 1 个匹配位置在两轮都满足无流程能交付。分开读场景随机分配检验和跨历史推广边界。用 `python -B -m research.paper.unit_sources` 检查公开输入，用 `python -B -m research.paper.evidence_units` 检查匿名计数。

## AI 辅助与检查记录

| 环节 | 工具与实际作用 | 自动检查 | 作者仍需复核 |
| --- | --- | --- | --- |
| 实验设计和实现 | OpenAI Codex 参与构造图、设计干预、生成实例、写代码和测试 | 冻结注册文件、枚举可行方案、反例测试 | 任务与研究问题的对应，替代解释，实验筛选过程 |
| 采集 | Codex 调度实验。GPT-6 Luna、Gemini 3.5 Flash-Lite 等作为受试系统 | 运行回执、输入匹配、实际工具操作、费用和故障留证 | 逐批区分写作者与执行者、版本、采集设置、资格与漏失 |
| 数学和统计 | Codex 辅助构造代价分解、符号检验、可达范围及复算程序 | 独立计数、合成反例、核对分母与缺失 | 自行验算关键等式、分配单位、无干扰假设和可重复性 |
| 研究记录 | Codex 辅助文献定位、生成研究笔记及内部图表 | 链接版本匹配、数据校验 | 阅读原文、自行写作和制图、逐项标注、记录实际验证 |

既有试点支持的是特定任务上的有条件差异。开放度阈值、模型升级的一般效应、内部记忆读取机制都仍待验证。请保留未得到预测结果的对照。作者应把不同对照的样本量与复用关系逐项核实。
