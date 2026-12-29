# Hybrid 本地 MCP

这个服务供 Codex 通过标准输入输出调用。它使用现有的 Hybrid 网页后端，只连接本机 127.0.0.1 的 8765 端口，不开放新网络端口，不直接读数据库，也不保存会话令牌。无需另开 MCP 命令窗口。

## 使用

以下项目根目录指仓库中的 scripts/workflow。配置示例中的 C:\Projects 为示例，请换成实际绝对路径。体验版使用独立端口，MCP 对接完整工作台的 8765 端口。

1. 双击项目根目录的「启动聊天.cmd」，保持工作台运行。
2. 在加载了 hybrid 服务的 Codex 对话中发出请求。如果旧对话还没有新工具，先新开对话。仍未出现时重启客户端。
3. 提交后可用返回的 url 打开对应分区的对话。新版工作台会通过 WebSocket 更新列表、运行状态和结果。首次升级后，旧标签页需刷新一次。

## 实时跟随

顶部绿点表示已连接。每个标签页可以分别设置模式，默认「跟随 AI」，刷新后保留本标签页的选择。

- 「跟随 AI」会进入来自 MCP 或外部 HTTP 接口的新任务。其他网页中手动发起的任务只更新同分区的列表及当前对话。
- 「仅同步」会停在当前对话，收到新的外部任务时提供「查看」入口。有草稿、附件、听写、文件编辑或弹窗时也会先提示。跨分区跳转会额外保护其他对话的草稿。输入内容和鼠标位置不在浏览器间同步。
- 「重连中」会自动重试并暂用定时刷新。恢复连接时拉取最新状态，断线期间多条外部任务按分区补入提醒队列，跟随最近一条。首次打开网页优先尊重地址中的对话。
- 同步包括任务开始、正在使用的模型、完成、失败、审批和对话管理。回复按当前模型接口一次返回全文。页面顶部的模型按钮控制你的下一次发送，本轮实际模型以消息内标注为准。
- WebSocket 与工作台共用 8765 端口，路径为 /ws。连接校验本机 Host、Origin 和会话令牌。通知只包含事件类型、项目和对话标识及跟随标记，正文由已验证的原有 HTTP 接口读取。直接写入数据库的外部脚本不会触发通知。

可以这样说：

- 用 Hybrid MCP 查看有哪些项目分区和真实模式可用的模型，不调用模型。
- 在默认分区用 Hybrid 跑一个模拟任务，题目为「帮我列一张文档校对清单」，把对话链接给我。
- 在指定分区找标题含「校对清单」的对话，读出最后一轮回复。遇到待审批就停下。

## 能力与边界

| 工具 | 行为 |
|---|---|
| list_projects | 返回可见分区的名称、ID 与可用性 |
| list_models | 返回 mock 或 hybrid 模式的模型 key、档位、可用性和模型窗口。未做模型连通性测试 |
| list_chats | 按分区、归档状态和标题分页查找对话 |
| read_turn | 按轮次读取问题或回复，支持限时等待、按字符分页和费用信息 |
| send_mock | 新建或续写纯文字模拟对话，会保存在 Hybrid |
| send_live | 向已配置的真实模型发送文本，可能收费或自动升档，需要指定可用的模型 key 并确认调用 |

两种提交都会保留记录。默认新建对话，不携带历史。若要续聊，请指定同一分区已完成的 room 及所需 history 范围。真实发送会将内容交给工作台配置的模型服务商，请先核对提交内容和费用。发生超时先查历史，不要重复发送。MCP 不提供上传文件、写文件、删除、代审批、修改配置或调用任意后端操作的工具。已有对话内容可能含私人信息，仅查询用户授权范围内的内容。

## 协作调度

1. 用 list_projects 和 list_models 检查分区和模型。budget_usd 为 null，usage_policy 为 provider。工作台只做统计，所有真实调用仍需明确授权。
2. 总任务只需调用 workflow_mock(text=总目标)，自动规划并生成工作流。经用户明确同意多次外发和可能计费后可使用 workflow_live，仍须提供 confirm_cost。两者都可以省略 steps。旧会话仅在模拟模式可用 send_mock，文字以「/工作流 」开头触发自动规划，「/工作流演示 」额外模拟一次退回。手动调度时，steps 每一项包含 task、model、after。after 填从 0 开始的前置编号数组，没有依赖时可并行。cross_review 为真时增加比较任务。真实任务用 workflow_live，确认多次外发和费用后才可传入 confirm_cost。
3. 用 list_workflows 找回任务，workflow_status 读取 room、tid 对应的最新版。T3 成果进入 external 时由当前 Codex 检查，用 submit_review 提交 pass、revise 或 uncertain 及意见。终审仍由用户操作。
4. 自动规划的任务在汇总稿审查通过后进入 pending，可补充 submit_summary，不需要人工触发汇总。手动指定分工的任务全部通过后进入 summary。Codex 汇总已验证结论和分歧，用 submit_summary 交给用户验收。网页自行发起的任务会直接进入人工验收。
5. control_workflow 支持 pause、resume、cancel、rerun、reassign。控制操作传入当前 version，过期需要重新读取。断线先核对已生成的结果，禁止自动重复发起真实调用。
6. project_memory 读取用户明确保存的本分区项目记忆。记忆和历史不能代替授权。

## 验证与维护

在项目根目录的 PowerShell 中运行下列命令。第一条使用临时分区和模拟模型，第二条只读连接正在运行的工作台。

~~~powershell
.\.venv\Scripts\python.exe -I -B -X utf8 .\hybrid_mcp\check.py
.\.venv\Scripts\python.exe -I -B -X utf8 .\hybrid_mcp\check.py --probe
codex mcp get hybrid
~~~

当前配置引用项目自身的 Python 虚拟环境，已验证使用 mcp 1.30.0 和 httpx 0.28.1。若重建环境，确保这两个依赖可用。移动项目时同步调整 Codex 配置中的路径。在 Codex 用户配置中仅需以下独立条目。writes 表示对产生写入的工具请求确认。

~~~toml
[mcp_servers.hybrid]
command = 'C:\Projects\hybrid-agent-zh-telemetry\scripts\workflow\.venv\Scripts\python.exe'
args = ['-I', '-B', '-X', 'utf8', 'C:\Projects\hybrid-agent-zh-telemetry\scripts\workflow\hybrid_mcp\server.py']
default_tools_approval_mode = "writes"

[mcp_servers.hybrid.tools.send_live]
approval_mode = "prompt"
~~~

如需取消注册，运行 codex mcp remove hybrid，然后新开对话。该操作保留 Hybrid 工作台和对话数据。
