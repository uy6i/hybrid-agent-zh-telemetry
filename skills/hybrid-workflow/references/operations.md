# Hybrid 任务操作

## 定位与接续

1. 先查 `list_projects`，从用户给的本机链接、分区名、任务标题或前文定位。无链接时查目标分区的 `list_workflows({project})`。按 `runs[]` 中的 `room`、目标、时间和模式确认，取 **`id` 作为 `tid`**。同一对话可以有多轮。无法唯一对应时给出最少候选供选择。不要把 Codex 对话 UUID 当作 Hybrid 任务号。
2. 按原 `mode` 查 `list_models`。用 `workflow_status({project,room,tid})` 核实目标、状态和当前 `version`。指定 `node` 可只看一项，默认返回全部。节点用 `index`，从 0 开始。标题可能截断，用 `task` 核实分工。交付取当前 `cycle` 和 `revision` 的答复。追溯退回时查节点 `history` 的 `result`、`comments` 和各版 `answer`，不要仅凭复审通过断言正文已改。
3. 直达链接优先用返回的 `url`，也可由 `list_chats` 匹配，格式为 `http://127.0.0.1:8765/?project=<project>#<room>`。同房间定位到对应轮次。「回放」读历史事件，禁止为回放而重跑。普通对话用 `read_turn`，长回复按 `next_offset` 分页。只有明确需要续写已完成对话时，才给新提交指定 `room` 和获准的历史范围。
4. 提交或变更后断线时，用 `list_workflows`、`list_chats` 和状态记录交叉核实。找到对应任务就接着读。无法判定请求是否已发出时，说明不确定性与重复计费风险，等用户决定。

## 手动分工

- 自动模式让 Hybrid 选能接受独立审查的 T1/T2 执行。想额外对照多路结论、列出分歧时可加 `cross_review:true`，不必为此手写步骤。若只为演示退回流程，在自动 `workflow_mock` 的 `text` 前加 `/工作流演示 `（末尾保留空格）。
- 必须指定主答模型或固定依赖时，传非空 `steps`。各项为 `{task,model,after}`，`model` 使用对应模式可用的 key。比如 `[{task:"整理给定数据",model:keyA,after:[]},{task:"据此推演风险",model:keyB,after:[0]}]`。无依赖项可并行，禁止循环依赖。审查由工作台安排，别重复建审查节点。手动指定 T3 主答可能等待当前 Codex 复核。
- 用户只给主题时，不硬编码示例任务、模型、分区 ID 或分支数。只有明确要求复用项目资料时才用 `project_memory` 读取相关分区内容，确认可外发范围后再选用。

## 状态与操作

只读请求到查询为止。处理当前任务时，每次变更都用刚读取的 `{project,room,tid,version}`，下文记为 `ref`。操作后重新查状态。版本冲突先重读再判断，不能照搬旧意见。真实模式的 `submit_review`、`resume`、`rerun`、`reassign` 都可能继续计费，需在授权范围内额外传 `confirm_cost:"确认真实调用"`。

| 任务 state | 下一步 |
| --- | --- |
| `running` | 查看 `planning`、`nodes` 和 `events`。规划时节点可为空。每次等待 0–20 秒，单次等待结束后仍在运行就继续查。 |
| `external` | 只处理同时满足节点 `state="external"` 和 `reviewer="Codex"` 的项。检查目标覆盖、证据、上游一致性和可执行性。调用 `submit_review({...ref,node:index,result,comments})`，结论用 `pass`、`revise` 或 `uncertain`，附可核查的理由。其他审查者（如 Antigravity）由对应方处理。 |
| `summary` | 确认各节点均为 `passed`，合并最新成果，保留分歧与未验证项。用 `submit_summary({...ref,text})` 提交一次，确认转入 `pending`。模拟汇总注明仅测试。 |
| `pending` | 将现有汇总和链接交给用户，等用户在工作台验收。不要再次提交汇总。 |
| `paused`、`interrupted`、`blocked` | 查看规划或节点的 `note` 和事件。核对未决请求、连接、独立审查者和暂停意图。问题解决且用户要求继续时才恢复。不能用同一模型自审。 |
| `attention` | 说明复审未通过或无法判断的原因，提出可行的修改或改派方案。不要无限重试。 |
| `scheduled`、`done`、`cancelled` | 分别报告已排期、已验收、已取消。不要另发任务。 |

用户要求暂停、取消、恢复、重跑或改派时用 `control_workflow({...ref,action})`，动作分别是 `pause`、`cancel`、`resume`、`rerun`、`reassign`。暂停只阻止后续分派，已发请求仍可能返回并计费。重跑或改派指定 `node`，改派按需给 `model` 和 `text`。提前说明受影响的下游节点与汇总将重算，未获授权不要扩大重跑范围。

## 连接异常

- MCP 存在但未连到 8765 时，确认端口没有其他服务，且用户要求启动工作台。在已安装的完整工作台目录（仓库中的 `scripts/workflow`）激活虚拟环境后运行 `python -m hybrid_agent.web --open`，Windows 也可运行该目录的「启动聊天.cmd」。再用 `list_projects` 核实。留意工作台启动会恢复已有定时计划。仅诊断时保持只读。
- 缺少 `workflow_mock` 或 `workflow_status` 时查实际工具清单，确认是否仍是旧连接。可在新会话重新加载已注册的 Hybrid MCP，必要时重启客户端。不要重装仓库、修改 API 配置、直写数据库或用网页绕过工具授权。
