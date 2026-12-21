# Frozen transfer of the completion checklist

This study gives GPT-6 Luna the same 128 decisions as [v37](../release-v37-checklist/REPORT.zh-CN.md).
Gemini 3.5 Flash-Lite wrote the old workflows. No authors or held-out tasks
were added. The reader runs a separate stateless session for each decision.
Each of 16 histories has a stable and a reversed goal. Each goal receives
four decisions on the same files and examples.

| Arm | Old workflow | Checklist |
|---|---|---|
| F0 | absent | absent |
| F1 | absent | present |
| O0 | present | absent |
| O1 | present | present |

The primary endpoint counts scenes with a submitted product in F1 versus F0.
There are 32 comparisons. A submission can be wrong. We track successful
delivery, rejection, route costs and reuse of the old procedure separately.
The positions of F and O and the order of goals are randomized before execution.
Each pair has its own independent checklist exchange within a scene.

The user content and tools are matched across readers. Provider protocols
and output enforcement differ. Results concern this transfer of fixed histories.
The reader has never authored these workflows.

[Protocol](../../protocols/checklist-transfer-v38.json) | [Allocation](plan.json) ·
[Offline controls](qualification.json) | [Prior sensitivity checks](../identification-controls/checklist-transfer/README.zh-CN.md)
