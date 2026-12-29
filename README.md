# Hybrid 中文 AI 工作流助手

给 Hybrid 一个目标，在网页上看任务怎样拆分、谁在执行、哪一项被退回，以及最后如何汇总。你可以直接在网页上操作，也可以让 Codex 负责跟进，自己在工作台验收。

**[下载完整 ZIP](https://github.com/uy6i/hybrid-agent-zh-telemetry/archive/refs/heads/main.zip)**　·　[让 AI 帮我安装](#让-ai-帮我安装)　·　[工作台使用指南](scripts/workflow/工作台使用指南.md)　·　[常见问题](#常见问题)

| 我想做什么 | 从哪里开始 | 需要准备什么 |
| --- | --- | --- |
| 先看一次分工、返修和回放 | [网页试跑](#网页试跑) | Python 3.11 或 3.12，无需密钥 |
| 在 Codex 里下任务、查进度、跨对话接续 | [使用项目总管](#使用项目总管) | 完整工作台、Hybrid MCP 和总管技能 |
| 预览文字修改、保存备份或撤销 | [练习文件修改](#练习文件修改) | 用自带的示例文件即可 |
| 让真实模型分析附件、写作或协作 | [接入真实模型](#接入真实模型) | 完整环境和模型服务凭据，可能计费 |

## 网页试跑

[下载并完整解压](https://github.com/uy6i/hybrid-agent-zh-telemetry/archive/refs/heads/main.zip)，进入能看到 `start.py` 的文件夹。首次启动需要联网下载依赖，会在这里创建独立环境 `.venv-mock`。建议使用 [Python 3.12](https://www.python.org/downloads/)。

- **Windows**　打开 **双击开始.cmd**，等到显示「自检通过」，输入 `3` 并回车。
- **macOS / Linux**　在这个文件夹打开终端，运行 `python3 start.py --web`。
- **只想检查环境**　运行 `python start.py --check`。macOS / Linux 把 `python` 换成 `python3`。

浏览器会打开[本机体验版](http://127.0.0.1:18765/)。保留终端窗口，在输入框下方依次点 **自动工作流** 和 **演示退回**，复制下方任务并发送。

```text
校园开放日，整理签到人员表；设计参观路线；列举物资与数量；安排志愿者轮班；制定雨天备用方案；最后核对时间和人手冲突
```

**怎么判断跑通了？** 右侧「流程」先出现五个分支。签到任务会退回一次，修改后再审。五项都通过后，工作台核对时间和人手冲突，最后生成汇总。看到 **7 / 7** 和 **等待人工验收**，就能点「回放」重看整个过程。

<p align="center">
  <a href="references/five-branches.png"><img src="references/five-branches.png" width="680" alt="校园开放日模拟结果，左侧列出汇总，右侧显示五个分支、冲突核对与汇总共七项工作，等待人工验收"></a>
</p>

模拟模式只验证流程，图中的用量是模拟值。回放读取已有记录，不会重新调用模型。退出工作台可在启动它的终端按 `Ctrl+C`。

## 使用项目总管

同一个校园开放日任务也可以从 Codex 发起。项目总管负责分工、检查各分支是否符合项目规则、跟进返修。正式交付时，它会分别给出**最终汇总报告**和**质检报告**，列出成果、验证证据和待解决的问题。

### 第一次连接

1. [安装并启动完整工作台](references/run.md#启动完整工作台)，确认能打开 [127.0.0.1:8765](http://127.0.0.1:8765/)。可以先用模拟模式。前面的 `18765` 体验版只供单独试跑。
2. [注册 Hybrid MCP 并安装总管技能](scripts/workflow/hybrid_mcp/README.md)。MCP 负责连接本机工作台，技能告诉 Codex 怎样调度与验收。已经配置过 MCP 的用户可直接[安装总管技能](scripts/workflow/hybrid_mcp/README.md#安装总管技能)。
3. 新开 Codex 对话，复制下面这句话。右侧工作台顶部开启「跟随 AI」时，会自动显示本次任务。

```text
使用 $hybrid-workflow，打开右侧工作台，免费模拟校园开放日接待方案的分工、审查和汇总。完成后给我任务链接。
```

### 下次接着做

换了对话，可以带上上次的任务链接，或者用分区和任务名称找回记录。

```text
使用 $hybrid-workflow，查看默认分区最近一次校园开放日任务。哪一项退回过？现在还需要我做什么？只查记录，不要重发。
```

「等待人工验收」表示汇总已就绪，请在工作台查看后自行决定是否通过。长任务按[交接规则](skills/hybrid-workflow/references/handoff.md)在上下文占用达到 65% 时整理资料，75% 起优先交接，尽量在 80% 前换窗。读数可能是估算值，缺少可靠数据时标为未知。自动换窗需要用户授权和宿主支持。

<details>
<summary><strong>仓库里有两个 SKILL.md，该装哪个？</strong></summary>

| 技能 | 适合谁 | 安装范围 |
| --- | --- | --- |
| [`$hybrid-workflow`](skills/hybrid-workflow/SKILL.md) | 日常在 Codex 下任务、复核进度、接续项目 | 单独复制 [skills/hybrid-workflow](skills/hybrid-workflow/) 整个目录，同时保留完整工作台和 MCP |
| [`$hybrid-agent-zh-telemetry`](SKILL.md) | 安装、调试或移植工作流，接入用量统计和文件审批 | 保留整个仓库，将根目录按技能名注册 |

要让 Codex 使用根目录技能，把完整仓库放到 `$CODEX_HOME/skills/`（默认 `~/.codex/skills/`），确保路径以 `hybrid-agent-zh-telemetry/SKILL.md` 结尾。下载目录如果带有 `-main`，可在创建虚拟环境前改名。打开新对话验证。

```text
请使用 $hybrid-agent-zh-telemetry，告诉我找到的 SKILL.md 路径，再用模拟模式演示审批和用量面板，不调用真实模型。
```

只用网页或终端时无需注册技能。安装技能不会附带模型账户或 API 额度。

</details>

## 让 AI 帮我安装

选一段复制给能操作本机文件和终端的 AI。如果它只能在云端运行，请让它给出你这台电脑上的操作步骤。

**只装免费体验版**

```text
请在我的电脑上安装 Hybrid 本地体验版并验证。
仓库 https://github.com/uy6i/hybrid-agent-zh-telemetry

检查 Python 3.11 或 3.12，下载完整仓库并解压到可写目录，保留已有安装和资料。
阅读 README.md 和启动脚本，运行 python start.py --check 验证。
只做本地模拟，不读取密钥或修改我的文档。告诉我安装位置、自检结果和下次打开方式。
```

**在 Codex 里使用项目总管**

```text
请在我的电脑上安装 Hybrid 完整工作台、Hybrid MCP 和 $hybrid-workflow 技能。
仓库 https://github.com/uy6i/hybrid-agent-zh-telemetry

先检查已有安装、分区和配置，能复用就复用，不覆盖已有资料。
按 references/run.md 启动 8765 工作台，按 scripts/workflow/hybrid_mcp/README.md 连接 Codex。
先只读验证分区和模型，再用校园开放日示例做一次免费模拟，停在待验收。
不读取密钥，不调用付费模型，不代替我验收。分别报告工作台、MCP 和技能的验证结果，
附上任务链接、安装位置和下次启动方式。无法验证的地方请明确说明。
```

## 练习文件修改

用 [sample.md](scripts/workflow/workspace/sample.md) 练习，先看差异，再决定是否保存。

1. Windows 打开 **双击开始.cmd** 后选 `2`。也可以在仓库根目录运行 `python start.py --edit`，macOS / Linux 用 `python3`。
2. 选 **1 修改文件** → `sample.md`，把 `林舟` 替换为 `林川`。预览会列出所有匹配位置。

```diff
-午后的雨刚停，林舟推开图书馆的玻璃门。
+午后的雨刚停，林川推开图书馆的玻璃门。
```

3. 第一次选 **3 取消修改**，核对原文未变。想练习保存时选 **1 保存并备份**。以后可从文件向导选 **3 撤销保存**，查看反向差异后确认。

**即使在体验版，确认保存也会改动文件。** 直接回车可保留待审稿，下次用同一个启动入口选 **2 继续审批**。[查看支持的格式、备份和撤销规则](references/files.md)

## 接入真实模型

[配置完整环境与模型服务](references/run.md#切换真实服务)后，可以在工作台选择真实模式，或在完整环境的 `scripts/workflow` 目录使用命令行。[只读分析](references/files.md#只读分析)用于总结附件，`hybrid-agent edit` 用于生成可预览的修改稿。

真实请求会把任务、选中的材料和必要的历史发给模型服务商。规划、执行、审查和返修都可能计费。AI 编辑会在预览前发送正文，保存文件仍需单独批准。请先脱敏，不要把密钥、私人文档、数据库或审计记录上传到仓库。

## 常见问题

| 遇到的问题 | 先检查这里 |
| --- | --- |
| 双击后窗口关闭或下载失败 | 完整解压到可写目录，在该目录运行 `python start.py --check` 查看提示。检查 Python、网络和磁盘空间。Linux 还需对应版本的 `venv` 组件。 |
| 网页能打开，Codex 却连不上 | 确认运行的是 `8765` 完整工作台，按[连接检查](scripts/workflow/hybrid_mcp/README.md#验证连接)分别检查服务、MCP 和技能。 |
| 终端演示前两次失败 | 菜单 `1` 故意让前两档失败，以演示自动升档。看到「流程结束」和「已完成」即正常。 |
| 找不到 AI 修改 | 体验版提供本地替换。在完整环境启用真实模式后，从同一终端运行 `hybrid-agent edit`。 |
| 更新后怎样保留记录 | 先备份 `scripts/workflow` 下的 `data`、`workspace` 和私有配置。解压到新目录重建环境，核对数据和 MCP 路径后再处理旧目录。 |

## 开发与集成

[执行和审查规则](references/workflow.md) · [模型池](scripts/workflow/models.yaml) · [MCP 工具表](scripts/workflow/hybrid_mcp/README.md#工具速查) · [独立用量统计模块](scripts/telemetry.py) · [MIT 许可证](LICENSE)

只看用量面板可在根目录运行 `python demo.py`，只需 Python 标准库。标准工作流使用 LangGraph 管理路由、状态与审批，CrewAI 负责分析与复核。实际费用以服务商账单为准。
