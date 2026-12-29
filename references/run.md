# 完整工作流安装与验收

只想本地体验？从根目录运行 `python start.py`，不必完成下列步骤。这个入口使用 .venv-mock 和 data/local.sqlite、data/local.jsonl，与完整环境的默认审批记录分开。请用创建审批时的同一入口继续处理。

## 模拟工作台

从仓库根目录运行 python start.py --web，或在启动菜单选 3。打开 [本地体验页](http://127.0.0.1:18765/)。体验版关闭真实模型、API 连接管理和外部工具注册。图片、OCR、Office 和真实模型调用需要完整环境。

## 安装完整环境

在独立目录使用 Python 3.11 或 3.12。以下是 PowerShell 示例，从仓库根目录开始。离线指安装依赖后无需请求模型服务。已有同名 Python 包时请使用新虚拟环境。

```powershell
python demo.py
cd scripts/workflow
python -m venv .venv
. .\.venv\Scripts\Activate.ps1
python -m pip install -e .
$env:EXECUTION_MODE = "mock"
hybrid-agent models
python run_demo.py
python -m unittest discover -s tests -v
```

macOS / Linux 使用以下命令，从仓库根目录开始。

~~~bash
cd scripts/workflow
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
export EXECUTION_MODE=mock
hybrid-agent models
python run_demo.py
python -m unittest discover -s tests -v
~~~

以后使用时，在 scripts/workflow 目录重新激活 .venv 即可。PowerShell 如果限制运行激活脚本，可以直接使用 .\.venv\Scripts\python.exe 和 .\.venv\Scripts\hybrid-agent.exe 代替相应命令，无须修改系统安全策略。

默认配置下，演示中 T1、T2 模拟失败，T3 成功。审批前和完成后均为 560 tokens，审计有 16 条事件。若仅需单独演示仪表盘，在仓库根目录运行第一行即可。

## 启动完整网页与桌面窗口

在 scripts/workflow 的完整环境中运行下面的命令，也可以在 Windows 双击该目录下的「启动聊天.cmd」或「启动桌面.cmd」。完整工作台使用本机 8765 端口，MCP 服务使用同一地址。需要 Codex CLI 时请先将可信的可执行程序加入 PATH。

~~~shell
python -m hybrid_agent.web --open
~~~

[网页用法](../scripts/workflow/工作台使用指南.md) · [MCP 工具](../scripts/workflow/hybrid_mcp/README.md)。桌面入口使用 Windows 托盘和 Edge 或 Chrome 的独立应用窗口。

## 文件操作

在 scripts/workflow 中完成上面的安装后，运行 hybrid-agent edit 或双击该目录的“审批修改.cmd”。在 PowerShell 中打开 hybrid 模式时，请从同一个终端启动向导，桌面双击默认使用 mock。参见 [只读附件和审批编辑](files.md)。

## 手动验证暂停和恢复

```powershell
$tid = [guid]::NewGuid().ToString("N")
hybrid-agent run --thread-id $tid --profile experiment --override T2=neon --tier T2 --task "检查章节人物关系"
hybrid-agent inspect --thread-id $tid
hybrid-agent resume --thread-id $tid --decision revise --feedback "补充时间顺序"
hybrid-agent resume --thread-id $tid --decision approve
hybrid-agent audit --thread-id $tid
```

仅在上一步等待审批时调用 resume。第二次暂停时本轮 560，累计 1120。批准不重复记账。测试拒绝时另起线程，把决定换成 reject。保留相同工作目录及数据库路径才能在新进程中恢复。

## 切换真实服务

1. 核实 models.yaml 中的模型名、供应商、单价、窗口和 enabled。使用对应的 OPENAI_API_KEY、ANTHROPIC_API_KEY 或 GEMINI_API_KEY 及可选的同前缀 BASE_URL。通过本机环境或当前工作目录的私有 .env 配置。不要把实际值粘贴到对话、仓库或截图中。
2. 仅在明确要调用真实服务时，在 PowerShell 设置 `$env:EXECUTION_MODE = "hybrid"`。模板只在显式启用 hybrid 后加载当前目录的 .env。若设置了 PYTHON_DOTENV_DISABLED=1，则不会加载。先用 `hybrid-agent models` 检查配置。真实请求会产生费用。
3. 单档验收时设置 `$env:MAX_STEP_RETRIES = "0"`，用新的线程执行 `hybrid-agent run --tier T2 --model opus --task "简述一条节水建议"`。查看实际模型和审批状态，按用户决定恢复。鉴权失败停止，不再测试其他档。结束后切回 mock，或关闭当前终端。

macOS / Linux 用 export EXECUTION_MODE=hybrid 切换模式，用 export MAX_STEP_RETRIES=0 限制重试。如需只读分析或审批，请在当前终端运行 hybrid-agent run 或 hybrid-agent edit，不要改用体验版入口。

默认运行数据在工作目录的 data 下。可通过 LANGGRAPH_CHECKPOINT_DB 和 AUDIT_LOG_PATH 指定独立路径。不要提交这些文件。
