# 中文 AI 工作流助手 · hybrid-agent-zh-telemetry

输入一个总目标，工作台会拆出子任务、分配模型、按依赖执行，并把每次送审、返修和汇总画在右侧。普通对话和文件审批可以单独使用。默认模拟模式，不需要 API 密钥。

**第一次用**可以[下载 ZIP](https://github.com/uy6i/hybrid-agent-zh-telemetry/archive/refs/heads/main.zip) 并完整解压。Windows 双击「双击开始.cmd」，选 **3 打开模拟工作台**。也可以在仓库根目录运行以下命令。

~~~shell
python start.py --web
~~~

### 用一句话试跑五个分支

在输入框下点「自动工作流」，选中「演示退回」，再发送下面这句话。

> 校园开放日，整理签到人员表；设计参观路线；列举物资与数量；安排志愿者轮班；制定雨天备用方案；最后核对时间和人手冲突

签到、路线、物资、轮班和雨天预案会分成五个独立分支。每个分区默认同时处理两项。等五项都审查通过，系统才会核对冲突，最后生成汇总稿。点击 **回放** 可重看退回和复审。模拟模式只验证流程，真实内容需接入模型。

![五分支模拟任务，左侧汇总结果，右侧显示七项工作及审查状态](references/five-branches.png)

[工作台使用指南](scripts/workflow/工作台使用指南.md) · [完整安装](references/run.md) · [MCP 调度](scripts/workflow/hybrid_mcp/README.md) · [审批和撤销](references/files.md)

### 在 Codex 里使用 Hybrid 项目总管

[hybrid-workflow](skills/hybrid-workflow/SKILL.md) 是可单独安装的 Codex 技能。它按总目标协调分工，在派工和验收时检查项目规则与跨系统冲突，正式交付时给出最终汇总报告和质检报告。

1. 按[完整安装说明](references/run.md)启动 8765 端口的工作台，按 [MCP 配置说明](scripts/workflow/hybrid_mcp/README.md)注册 `hybrid`。18765 端口的体验版仅用于单独试跑。
2. 把 [skills/hybrid-workflow](skills/hybrid-workflow/) 整个文件夹复制到 `$CODEX_HOME/skills/`，未设置 `CODEX_HOME` 时使用 `~/.codex/skills/`。已有同名技能时先备份。
3. 在 Codex 新对话中试一句「使用 `$hybrid-workflow` 打开右侧工作台，免费模拟校园开放日的分工、审查和汇总」。调用真实模型前需明确授权发送内容及多次计费。

长任务按[交接规则](skills/hybrid-workflow/references/handoff.md)在上下文占用达到 65% 时整理资料，尽量在 80% 前换窗。随附的只读脚本可在本机根据当前 Codex 线程最近一次请求的用量估算占比。没有可靠读数时标为未知，自动换窗取决于用户授权和宿主支持。

## 1 · 复制给 AI，让它帮你安装

把下面整个方框发给 AI，仓库链接已经写在里面。

```text
请在我的电脑上安装并验证这个中文工作流 Skill：
https://github.com/uy6i/hybrid-agent-zh-telemetry

先确认你能操作我的电脑。若只能浏览网页或只能操作云端沙箱，请说明限制，按我的系统教我手动安装，不要声称已经装到本机。

1. 阅读 README.md 和 SKILL.md，检查启动脚本。下载完整仓库，保留目录结构。使用稳定、可写的目录，文件夹命名为 hybrid-agent-zh-telemetry。已有同名目录时保留我的文件和历史记录，不要覆盖。
2. 如果你支持本地 Skills，请按自己平台的官方方式注册这个目录，确保 SKILL.md 在技能目录的第一层。不支持时，把它作为独立应用安装，并告诉我区别。
3. 检查 Python 3.11 或 3.12。缺少时先告诉我如何安装，获得许可后再安装系统软件。进入仓库根目录，用合适的 Python 运行 start.py --check。只做本地模拟，不读取 .env，不使用密钥，不调用付费模型，不修改我的文档。
4. 等看到“自检通过”再报告结果。分别说明 Skill 是否被识别、程序是否跑通、安装在哪个本机目录，以及我下次怎样打开。若还需重启客户端，请告诉我重启后怎么验证。最后教我用 sample.md 预览一次改名并取消，不要代我保存。
```

能打开 GitHub 链接的 AI 不一定有权限安装程序。**只会聊天的 AI 可以指导你操作；能访问本机文件和终端的 AI 才能代装。** 如果 AI 只在云端运行，安装的程序也只在那台云端电脑上。

## 2 · 不用 AI，自己安装

准备一台能联网的电脑，推荐 [Python 3.12](https://www.python.org/downloads/)。首次运行会下载依赖，在当前文件夹创建独立环境 `.venv-mock`。之后可离线体验，程序不会自动调用付费模型。

### Windows

1. [下载完整 ZIP](https://github.com/uy6i/hybrid-agent-zh-telemetry/archive/refs/heads/main.zip)，右键选择 **全部解压**。请放在自己能写入、以后也容易找到的位置。
2. 打开解压后的文件夹，找到和 `README.md` 放在一起的 **双击开始.cmd**，双击它。若提示找不到 Python，先安装 Python 3.12，安装时勾选 **Add Python to PATH**，再重新打开。
3. 等待屏幕出现 **自检通过**。输入 `1` 看演示，输入 `2` 打开文件向导，输入 3 进入模拟网页。以后仍然双击这一个文件。

### macOS / Linux

解压后在包含 `start.py` 的文件夹打开终端，执行下面的命令。首次使用请确认 `python3 --version` 至少是 3.11。

```bash
python3 start.py
```

想检查是否装好但不打开菜单，运行 `python3 start.py --check`。Windows 上可用 `python start.py --check`。

## 3 · 第一次动手，给故事主角改名

先用仓库自带的 [sample.md](scripts/workflow/workspace/sample.md) 练习，不需要拿自己的文档试。

1. 启动菜单选 **2 打开文件修改与撤销向导**，接着选 **1 修改文件**，选择 `sample.md`。
2. 原文输入 `林舟`，回车。新文字输入 `林川`，再回车。所有匹配处都会显示在预览里。

```diff
-午后的雨刚停，林舟推开图书馆的玻璃门。
+午后的雨刚停，林川推开图书馆的玻璃门。
```

3. 第一次建议选 **3 取消修改**，确认原文件没变。想练习保存，可以再试一次，选 **1 保存并备份**。

| 想做什么 | 怎么操作 |
|---|---|
| 再改一版 | 在预览页选 **2 重新修改**，针对原稿重新输入要求 |
| 还没决定 | 在预览页直接回车，下次进入文件向导选 **2 继续审批** |
| 撤销已保存的修改 | 进入文件向导选 **3 撤销保存**，选记录，看完反向差异再确认 |
| 换成自己的文章 | 把 UTF-8 编码的文本副本放进 `scripts/workflow/workspace`，重新打开文件向导 |

文件在预览后又被改过时，程序会停止覆盖。备份和待审记录保存在本机，换电脑或升级前请保留 `scripts/workflow/data` 和自己的工作文件。

## 4 · 我装好的是哪一种？

| 入口 | 可以做什么 | 是否需要密钥 |
|---|---|---|
| `start.py` 或双击开始 | 本地文字替换、预览、备份、撤销，模拟多模型审批和用量面板 | 不需要 |
| python start.py --web | 一句话编排、逐级审查和流程图回放，使用本机 18765 端口 | 不需要 |
| [SKILL.md](SKILL.md) | 让支持 Skills 的 AI 按这套步骤处理任务，需在对应客户端注册 | 取决于你使用的 AI 客户端 |
| [完整工作流](references/run.md) | 启用真实模型分析、润色、审查和自动升档 | 真实调用需要服务凭据，可能收费 |

**本地体验版可以真的替换文字。自由润色、总结和审稿需要模型。** 演示里的 560 tokens 是模拟值。安装 Skill 不会自动获取聊天软件的订阅或 API 额度。

### 怎么让 Codex 识别？

按 [Codex 官方技能目录说明](https://learn.chatgpt.com/docs/build-skills)，将完整文件夹放到个人技能目录，最终结构如下。Windows 上的个人主目录可以在资源管理器地址栏输入 `%USERPROFILE%` 打开。

```text
主目录/.agents/skills/hybrid-agent-zh-telemetry/
├── SKILL.md
├── start.py
├── references/
└── scripts/
```

如果解压出来的文件夹带有 `-main`，把它改名为 `hybrid-agent-zh-telemetry`。确保没有多套一层同名文件夹。打开新对话，输入下面这句话；若没有识别到，重启客户端再试。

```text
请使用 $hybrid-agent-zh-telemetry，告诉我你找到的 SKILL.md 路径，
然后用模拟模式演示审批和用量面板，不调用真实模型。
```

### 我想用真实 AI 读文件和润色

按[完整安装与模型配置](references/run.md)准备单独的完整环境。核实服务商提供的模型名、价格、接口地址和权限，示例配置需要按实际情况调整。完成后在该环境的 `scripts/workflow` 目录运行以下命令。

```shell
hybrid-agent run --file ./workspace/sample.md --task "总结这一章，列出人物关系"
hybrid-agent edit
```

第一行只读分析，第二行打开审批向导。真实模式下选 AI 修改会把文件内容发给模型，**发送发生在预览之前，保存仍需你批准**。不要上传密钥、私密文件、检查点或审计记录。完整环境提供多文件、Office、PDF、图片和源代码处理，文件编辑受项目权限和审批设置约束。[格式、限制与撤销说明](references/files.md)

## 常见问题

- **点了没反应？** 确认已经完整解压。在 Windows 文件夹地址栏输入 `cmd` 并回车，再输入 `python start.py --check`，就能看到具体提示。
- **第一次下载失败？** 检查网络、磁盘空间和目录写入权限，再运行同一入口。Linux 若提示缺少 venv，请先安装与 Python 版本匹配的 venv 组件。
- **为什么演示出现两次失败？** 演示故意让 T1、T2 失败，展示自动切换到 T3。看到“流程结束”和“已完成”就说明演示成功。
- **为什么没有 AI 修改按钮？** 双击开始固定为免费本地体验。请按完整配置说明，在启用 hybrid 的同一个终端运行 `hybrid-agent edit`。
- **怎么更新？** 先下载新版到新目录并自检。旧目录里的工作文件、备份和本地配置先保留。虚拟环境不要跨目录搬移。

## 给开发者

[工作流与路由规则](references/workflow.md) · [模型池配置](scripts/workflow/models.yaml) · [独立 Token 统计模块](scripts/telemetry.py) · [MIT 许可证](LICENSE)

只想看仪表盘时，在根目录运行 `python demo.py`，只需要 Python 标准库。正式工作流由 LangGraph 管理路由、状态和审批，CrewAI 执行分析与复核。Token、上下文余量和费用仅作估算，以服务商账单为准。
