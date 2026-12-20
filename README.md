# hybrid-agent-zh-telemetry

A reusable AI Agent Skill for LangGraph & CrewAI.

用简体中文分析和审查任务，按难度选择模型，遇到质量问题时升档，并在人工审批前展示用量、费用和剩余上下文。审批后可以继续、修订或终止，SQLite 保存进度，JSONL 记录执行过程。

## 读文件或审批修改

按 [安装步骤](references/run.md) 准备环境后，在 scripts/workflow 下运行以下示例。

~~~powershell
hybrid-agent run --file ./workspace/sample.md --task "总结这一章，列出人物关系"
hybrid-agent edit
~~~

第一条命令只读文件。第二条打开中文审批向导，Windows 用户也可以双击 [审批修改.cmd](scripts/workflow/审批修改.cmd)。选择文件后可做免费本地替换，显式启用 hybrid 后可选 AI 润色。先看差异，再决定保存、修订、取消或稍后处理。保存时自动备份，撤销前再次预览。

[查看支持的格式、安全限制与撤销步骤](references/files.md)

## 先试一下

只想看仪表盘？在仓库根目录运行 `python demo.py`，只需 Python 标准库。第二轮模拟修订会显示加价预警。

```text
【用量仪表盘】
输出语言：简体中文
当前模型：T1:demo (local/mock)
本次消耗：输入 3,000 / 输出 600 / 合计 3,600 tokens，估算费用 0.000000 USD（模拟用量）
累计消耗：输入 3,320 / 输出 840 / 合计 4,160 tokens，估算费用 0.000000 USD
上下文窗口：总容量 8,192 / 本次已用约 3,600（43.95%） / 剩余可用约 4,592 tokens
距加价悬崖（4,096）：还剩约 496 tokens，已接近阈值
```

要跑完整流程，在独立 Python 3.11 或 3.12 虚拟环境中执行以下命令。演示固定使用模拟数据，不需要 API 密钥。

```shell
cd scripts/workflow
python -m pip install -e .
python run_demo.py
python -m unittest discover -s tests -v
```

## 工作流

```mermaid
flowchart TD
  A[校验任务] --> B[双线模型路由] --> C[上下文检查]
  C --> D[分析员与审查员] --> E{质量门禁}
  E -->|未通过且可重试| F[选择下一档] --> C
  E -->|通过| G{人工审批}
  G -->|修订| C
  G -->|通过或免审| H[中文结果与用量面板]
  G -->|拒绝| J[终止或安全降级]
  D -->|鉴权或预算异常| J
  E -->|重试耗尽| J
```

- **作为 Skill**，将整个仓库放到工具的 Skills 目录下，保留目录名 hybrid-agent-zh-telemetry。可请求“使用 $hybrid-agent-zh-telemetry，为小说审稿节点接入审批、升档和用量统计，先用 mock 验收”。
- **作为 Python 模板**，查看 [运行步骤](references/run.md)、[模型池](scripts/workflow/models.yaml) 与 [工作流说明](references/workflow.md)。示例模型和定价需要按自己的服务配置。
- **只接入统计**，复制 [独立模块](scripts/telemetry.py)，按 [SKILL.md](SKILL.md) 的三步示例接入。中文由提示词引导，费用和窗口余量为估算。

真实调用需要显式启用 hybrid。请勿公开密钥、私有任务、SQLite 数据库或审计日志。
