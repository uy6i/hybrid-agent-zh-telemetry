# 安装与运行 Hybrid

[返回首页](../README.md) · [工作台操作](../scripts/workflow/工作台使用指南.md) · [连接 Codex](../scripts/workflow/hybrid_mcp/README.md) · [文件审批与撤销](files.md)

| 选哪个入口 | 适用场景 | 以后怎么打开 |
| --- | --- | --- |
| 体验版 · `18765` | 免费模拟、流程图回放、本地文字替换 | 仓库根目录双击「双击开始.cmd」选 `3`，或运行 `python start.py --web` |
| 完整版 · `8765` | 连接 Codex、文档与 OCR、真实模型，也能免费模拟 | 在 `scripts/workflow` 运行「启动聊天.cmd」或使用下方完整环境的 Python |

只想体验分工和回放，直接看[首页试跑](../README.md#网页试跑)。需要接入 Codex 时从下一节开始，无需先装体验版。两种入口的运行记录分开存放，请用原入口处理待审任务。

## 启动完整工作台

下载[完整仓库](https://github.com/uy6i/hybrid-agent-zh-telemetry/archive/refs/heads/main.zip)，全部解压到长期使用、可写的目录。**仓库根目录**就是能看到 `start.py`、`scripts` 和 `skills` 的那一层。以下示例使用 Python 3.11 或 3.12，首次安装需要联网，先保持模拟模式。

### Windows PowerShell

在仓库根目录打开 PowerShell。以下命令直接使用虚拟环境内的 Python，无需修改执行策略。

```powershell
Set-Location -LiteralPath .\scripts\workflow
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
$env:EXECUTION_MODE = "mock"
.\.venv\Scripts\python.exe -m hybrid_agent.web --open
```

以后双击 `scripts\workflow\启动聊天.cmd` 打开网页。需要独立窗口和托盘时，使用同一目录的 `启动桌面.cmd`。

### macOS 或 Linux

在仓库根目录打开终端。

```bash
cd scripts/workflow
python3 -m venv .venv
.venv/bin/python -m pip install -e .
EXECUTION_MODE=mock .venv/bin/python -m hybrid_agent.web --open
```

以后进入 `scripts/workflow`，执行最后一行即可。

### 确认启动成功

保持启动服务的终端打开。访问 [本地工作台](http://127.0.0.1:8765/)，若已跟随到某个任务，先点「新对话」。确认发送模式为「模拟模式」。点击「自动工作流」，发送下面这条任务。

```text
为校园开放日设计半天的接待方案和物资清单
```

点「执行明细 → 流程图」，看到两个工作项、一个汇总项和「已交付」说明模拟流程跑通。关闭页面不会自动停止服务。在启动服务的终端按 `Ctrl+C` 可停止前台进程。

- **想从 Codex 下任务**　保持工作台运行，另开一个终端，按[连接与验证步骤](../scripts/workflow/hybrid_mcp/README.md)操作。
- **想直接用网页**　查看[自动工作流、流程图和回放](../scripts/workflow/工作台使用指南.md)。
- **想处理文件**　Windows 可在 `scripts/workflow` 双击「审批修改.cmd」。命令行用户先按下节进入环境，再看[示例文件练习](files.md#第一次练习)。

## 使用完整环境的命令行

新开终端，从仓库根目录进入 `scripts/workflow` 并激活 `.venv`。后文的 `hybrid-agent`、`python` 都在这个环境里执行。

**Windows PowerShell**

```powershell
Set-Location -LiteralPath .\scripts\workflow
. .\.venv\Scripts\Activate.ps1
$env:EXECUTION_MODE = "mock"
hybrid-agent models
```

如果无法激活，可以留在此目录，直接使用 `.\.venv\Scripts\hybrid-agent.exe` 和 `.\.venv\Scripts\python.exe`。

**macOS 或 Linux**

```bash
cd scripts/workflow
source .venv/bin/activate
export EXECUTION_MODE=mock
hybrid-agent models
```

`hybrid-agent models` 显示配置的模型和可用状态，不会测试服务商连通性。需要真实模式时，先阅读下一节。

## 切换真实服务

**真实请求会发送内容并可能多次计费。** 请核对服务商、模型、发送范围、历史和价格。将密钥保存在本机，避免放进聊天、公开配置和截图。模拟演示与实际 API 调用分开验证。

### 在工作台配置

1. 打开完整工作台左下角的「账户与设置」，选择「切换 API」→「添加 API」。填写服务地址、凭据和可用模型。按实际模型分配档位，确保执行与审查可以使用不同的模型。
2. 在「全局设置」里核对「允许真实模型调用」。保存或切换 API 后默认回到模拟模式。跟随任务时，展开「下次发送设置」选择真实模型。点击模型名可核对推理强度和最大输出。
3. 先核对一条不含隐私的小任务。使用自动工作流时，规划、并行执行、审查和返修都可能产生费用。通过 Codex 发起时，还需明确授权本次外发和多次计费。

### 在命令行配置

核对 [models.yaml](../scripts/workflow/models.yaml) 中的模型名称、供应商、启用状态、单价与窗口。参考 [env.template](../scripts/workflow/env.template)，在当前进程环境或 `scripts/workflow/.env` 填写实际使用的 `OPENAI_API_KEY`、`ANTHROPIC_API_KEY`、`GEMINI_API_KEY` 及对应的 `BASE_URL`。只需配置选用的服务。

- PowerShell 使用 `$env:EXECUTION_MODE = "hybrid"`。
- macOS / Linux 使用 `export EXECUTION_MODE=hybrid`。

仅在启用 `hybrid` 时才会尝试加载当前目录的 `.env`。`PYTHON_DOTENV_DISABLED=1` 会阻止加载。请把同一服务的地址和密钥配在同一个来源。工作台优先读取项目中的配对配置，避免与其他软件的环境变量混用。

运行 `hybrid-agent models` 检查后，在同一终端使用 `hybrid-agent run` 或 `hybrid-agent edit`。可按模型支持的参数传入 `--effort` 和 `--max-output-tokens`。想限制单次试验的重试次数，可把 `MAX_STEP_RETRIES` 设为 `0`。测试结束后切回 `mock` 或关闭终端。

## 验证与排错

<details>
<summary>运行演示和测试套件</summary>

在已激活的完整环境保持 `mock`，从 `scripts/workflow` 目录运行。

```shell
python run_demo.py
python -m unittest discover -s tests -v
```

演示会模拟 T1、T2 失败，再由 T3 完成。默认示例在等待审批和流程结束时各显示一次用量面板，批准不会重复记账。仅查看独立仪表盘可从仓库根目录运行 `python demo.py`。

</details>

<details>
<summary>手动验证标准工作流的暂停、修订与恢复</summary>

下面是 PowerShell 模拟示例。先创建任务并查看检查点。

```powershell
$env:EXECUTION_MODE = "mock"
$tid = [guid]::NewGuid().ToString("N")
hybrid-agent run --thread-id $tid --profile experiment --override T2=neon --tier T2 --task "检查章节人物关系"
hybrid-agent inspect --thread-id $tid
```

仅在等待审批时执行下一步。先提交修订要求，再由你检查新稿并决定是否通过。

```powershell
hybrid-agent resume --thread-id $tid --decision revise --feedback "补充时间顺序"
```

决定通过后再执行下面的命令。要拒绝时将 `approve` 改成 `reject`。

```powershell
hybrid-agent resume --thread-id $tid --decision approve
hybrid-agent audit --thread-id $tid
```

</details>

## 保留记录和升级

默认数据位于 `scripts/workflow/data`。体验版使用 `local.sqlite` 和 `local.jsonl`，完整版默认使用 `checkpoints.sqlite` 和 `audit.jsonl`，也可以通过 `LANGGRAPH_CHECKPOINT_DB` 和 `AUDIT_LOG_PATH` 指定路径。保留原分区、工作目录和记录，才能找回原任务。

升级前先备份数据、工作文件和本机配置。新目录重新创建虚拟环境，移动安装后同步检查 MCP 的绝对路径。确认能打开原记录后再处理旧目录。请勿提交私密文件、检查点、备份或密钥。
