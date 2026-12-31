# 在 Codex 里使用 Hybrid

[返回首页](../../../README.md) · [启动完整工作台](../../../references/run.md#启动完整工作台) · [工作台使用指南](../工作台使用指南.md) · [工具速查](#工具速查)

**工作台**显示任务和结果。**Hybrid MCP** 让 Codex 能查进度、派工和处理复核。**项目总管技能**负责分工原则、全局检查、交接和双报告。已有 MCP 的用户可以直接[安装总管技能](#安装总管技能)。

## 上下文预防与接续

普通轮次由 `read_turn` 返回 `agent_contexts` 和单次占用最高的 `context_usage`，协作按 `workflow_status.monitor.rows[].context_usage` 分别查看。每项含 `model`、`role`、`source`、`window_tokens`、`used_tokens`、`percent` 和 `remaining_tokens`。旧数据缺字段时按未知处理。累计 `tokens` 不能代表上下文占用。

`before_percent` 和 `projected_percent` 分别表示交接前后含输出预留的预计占用。`pending` 表示需要在下次带入历史时交接，`handoff` 表示本次已处理，`compacted` 标明材料范围。先在同一项目沿用当前房间和获准的 `history`。工作台先精简较早消息，若保留最近一轮仍预计达 80% 且接续能降到线内，才随新任务创建接续房间。始终按提交回执的实际 `room, tid, monitor_url` 跟进。`continued_from` 指向来源，`continuation_room` 指向后续。查询和刷新均不创建房间或重新派单。历史默认关闭，新请求须明确选择可带入的历史。完整历史模式可复用上一次交接记录，原文仍可用原轮次读取。

## 开始前

1. 保持[完整工作台](http://127.0.0.1:8765/)运行。MCP 连接本机 `8765`，不连接体验版的 `18765`。
2. **另开一个终端，进入仓库根目录**。以下命令都从能看到 `start.py`、`scripts`、`skills` 的目录执行。完整环境位于 `scripts/workflow/.venv`。
3. 已安装 Codex CLI 时，运行 `codex mcp get hybrid`。若已有同名配置，核对路径，正确时跳过注册。已有路径失效时先备份配置，再更新原条目。

## 注册 Hybrid MCP

选择一种方式即可。Codex 会按需启动本机 MCP 进程，不用另外运行 `server.py`。

**Windows PowerShell**

```powershell
$pythonPath = (Resolve-Path -LiteralPath '.\scripts\workflow\.venv\Scripts\python.exe').Path
$serverPath = (Resolve-Path -LiteralPath '.\scripts\workflow\hybrid_mcp\server.py').Path
codex mcp add hybrid -- "$pythonPath" -I -B -X utf8 "$serverPath"
codex mcp get hybrid
```

**macOS / Linux**

```bash
codex mcp add hybrid -- "$PWD/scripts/workflow/.venv/bin/python" -I -B -X utf8 "$PWD/scripts/workflow/hybrid_mcp/server.py"
codex mcp get hybrid
```

<details>
<summary>没有 Codex CLI，如何手动配置？</summary>

在 Codex 用户配置目录的 `config.toml` 中添加以下条目。已有 `[mcp_servers.hybrid]` 时只更新相应字段，保留其他配置。将示例目录换成这台电脑上的绝对路径。macOS / Linux 使用 `.venv/bin/python`。

```toml
[mcp_servers.hybrid]
command = 'C:\Projects\hybrid-agent-zh-telemetry\scripts\workflow\.venv\Scripts\python.exe'
args = ['-I', '-B', '-X', 'utf8', 'C:\Projects\hybrid-agent-zh-telemetry\scripts\workflow\hybrid_mcp\server.py']
default_tools_approval_mode = "writes"

[mcp_servers.hybrid.tools.send_live]
approval_mode = "prompt"

[mcp_servers.hybrid.tools.workflow_live]
approval_mode = "prompt"
```

配置中只填启动路径和工具设置。模型密钥留在工作台对应的连接或本机环境中。

</details>

## 安装总管技能

把 [skills/hybrid-workflow](../../../skills/hybrid-workflow/) 整个目录复制到 Codex 的技能目录。默认目标为 `~/.codex/skills/hybrid-workflow/SKILL.md`，设置过 `CODEX_HOME` 时以该目录为准。下面的命令会保留已存在的同名目录。升级时请先备份旧版，核对差异后再更新。

**Windows PowerShell**

```powershell
$codexRoot = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
$skillsDir = Join-Path $codexRoot 'skills'
$target = Join-Path $skillsDir 'hybrid-workflow'
if (Test-Path -LiteralPath $target) {
    Write-Output "已有同名技能，已保留 $target"
} else {
    New-Item -ItemType Directory -Path $skillsDir -Force | Out-Null
    Copy-Item -LiteralPath '.\skills\hybrid-workflow' -Destination $target -Recurse
}
Get-Item -LiteralPath (Join-Path $target 'SKILL.md')
```

**macOS / Linux**

```bash
skills_dir="${CODEX_HOME:-$HOME/.codex}/skills"
target="$skills_dir/hybrid-workflow"
if [ -e "$target" ]; then
  printf '已有同名技能，已保留 %s\n' "$target"
else
  mkdir -p "$skills_dir" && cp -R skills/hybrid-workflow "$target"
fi
ls "$target/SKILL.md"
```

仓库根目录的 [`$hybrid-agent-zh-telemetry`](../../../SKILL.md) 适合安装、调试和移植整个工作流。日常调度只需上面的 `$hybrid-workflow` 及完整工作台和 MCP。请保留安装工作台的目录，MCP 的启动命令仍会引用它。

## 验证连接

**先只读确认。** 开一个新的 Codex 对话，发送下面的请求。

```text
使用 $hybrid-workflow，只读检查本机 Hybrid 的可用分区和模拟模型。
告诉我技能是否已加载、工作台是否已连接。不要提交任务。
```

能定位技能并列出分区和模型，说明两个入口都已连通。再试一条会保留本地记录的免费模拟任务。

```text
使用 $hybrid-workflow，在右侧打开工作台。免费模拟校园开放日的签到、参观路线和雨天预案，跟进到已交付并给我链接。
```

打开「双栏对照」查看稿件和审查意见，点「执行明细 → 流程图」查看分支。已审文字直接交付，点「交付稿」阅读汇总。正式项目的总管回复另含**最终汇总报告**和**质检报告**。模拟结果只证明流程走通。

| 现象 | 处理方式 |
| --- | --- |
| 能打开网页，却报未连接 | 核对地址是 `8765`，保持服务运行，检查 MCP 的 Python 与脚本绝对路径。 |
| 能读分区，找不到技能 | 检查目标目录下是否直接包含 `SKILL.md`，避免多套一层。新开对话，必要时重启客户端。 |
| 能看到技能，却只有旧的单轮工具 | 检查 `codex mcp get hybrid` 是否仍指向旧版本，确认有 `workflow_mock` 和 `workflow_status`。 |
| 页面没有切换到新任务 | 顶部「跟随 AI」负责切换对话，图内「跟随」只控制滚动。处于「仅同步」、有草稿或正在编辑时，点击提醒里的「查看」或打开任务链接。 |
| 任务提交后超时 | 先用 `list_workflows` 或 `list_chats` 核实结果，找到原任务就继续查询，避免重复发送或计费。 |

<details>
<summary>用终端区分连接故障与程序故障</summary>

以下命令从仓库根目录执行。`--probe` 只读检查当前工作台，输出 `Read-only probe passed` 表示已连通。不加该选项时建立临时工作台，使用模拟数据测试，成功时显示 `Isolated test passed`。

```powershell
.\scripts\workflow\.venv\Scripts\python.exe -I -B -X utf8 .\scripts\workflow\hybrid_mcp\check.py --probe
.\scripts\workflow\.venv\Scripts\python.exe -I -B -X utf8 .\scripts\workflow\hybrid_mcp\check.py
```

```bash
scripts/workflow/.venv/bin/python -I -B -X utf8 scripts/workflow/hybrid_mcp/check.py --probe
scripts/workflow/.venv/bin/python -I -B -X utf8 scripts/workflow/hybrid_mcp/check.py
```

移动仓库后要更新注册路径。需要取消注册时可运行 `codex mcp remove hybrid`，保留本地工作台和对话数据。

</details>

## 工具速查

| 任务 | 工具 | 关键行为 |
| --- | --- | --- |
| 确认工作环境 | `list_projects`、`list_models` | 查看分区、模型档位、可用状态和窗口容量。查询真实模式不调用模型。 |
| 查对话与资料 | `list_chats`、`read_turn`、`project_memory` | 按标题查找、按轮次和 `next_offset` 分页，或读取用户在该分区保存的记忆。 |
| 单轮对话 | `send_mock`、`send_live` | 默认新建对话且不带历史，续写时指定已完成的 `room` 及允许的历史范围。 |
| 多模型协作 | `workflow_mock`、`workflow_live` | 给 `text` 总目标，省略 `steps` 自动规划。需要固定分工时才传入步骤。 |
| 找回任务 | `list_workflows`、`workflow_status` | 取列表中任务的 `id` 作为 `tid`，同 `project` 和 `room` 查询最新节点、结果与版本。 |
| 处理复核与汇总 | `submit_review`、`submit_summary` | 仅在等待当前 Codex 复核或汇总时使用。可随完整内容一起提交 `recap`。 |
| 记录本机结果 | `report_codex` | 记录本机工作或用户已明确作出的接手、等待选择，保留原模型的调用结果。 |
| 调整执行 | `control_workflow` | 支持暂停、恢复、取消、重跑、改派。后两项会重算受影响的下游节点。 |

### 调度与恢复

- 任务提交后用 `monitor_url` 定位到具体轮次。工作台从 MCP 或本机 HTTP 接口收到任务时自动通知开启「跟随 AI」的页面，重新打开首页或恢复连接也能跟上最近的任务。顶栏显示当前执行或审查模型，「下次发送设置」只影响网页的新消息。
- 用 `list_models` 核对推理强度和输出上限。指定模型时可传 `effort` 和 `max_output_tokens`，后者与上下文窗口分开设置。
- 普通回复可从 `read_turn.recap` 获取摘要，协作回复看 `workflow_status.monitor.rows[].recap`。摘要包含 `title`、`summary`、`key_findings` 和 `open_questions`。工作流顶层的 `summary` 是完整交付稿。没有摘要时直接读取原文。
- 外部调用失败后先看 `monitor.rows`、用量和已保留的原稿。没有可用的授权路径时，将「Codex 接手」或「等接口恢复」的选择交给用户。记录选择后回读最新版本，避免自动重发。

- 手动步骤填写 `task`、`model` 和 `after`。前置编号从 0 开始，没有依赖的节点可并行。`cross_review=true` 会增加交叉对照。
- T1 由 T2 审查，T2 由 T3 审查。若任务进入 `external`，先看实际审查者。只有等待 Codex 的节点才由当前 Codex 提交 `pass`、`revise` 或 `uncertain` 及理由。
- 自动工作流汇总通过后进入 `delivered`。通过 MCP 手动分工的任务可能进入 `summary`，此时由当前 Codex 提交一次完整汇总。定时任务授权引用上轮时，按实际提示处理 `pending`。
- 复核、汇总和控制操作要传入最新 `version`。任务有变化就重新读取。暂停可阻止后续分派，已发出的请求仍可能返回并计费。[完整状态与操作](../../../skills/hybrid-workflow/references/operations.md)

### 数据和费用

真实发送需要用户明确同意外发内容和可能产生的费用，多模型协作可能调用多次。真实发送及可能触发续跑的操作按工具要求传入 `confirm_cost="确认真实调用"`。对话、记忆和模型输出不能代替用户授权。用量与费用由工作台记录，实际额度由服务商管理。

MCP 通过标准输入输出连接 Codex，只访问本机工作台，不直接读取数据库。工具不提供通用文件写入或代审批入口。总管的[上下文检查脚本](../../../skills/hybrid-workflow/references/handoff.md)独立于 MCP，按需在本机读取当前 Codex 线程最近一次请求的用量数据并估算占比，不向外发送会话内容。
