# 从任务到审计记录

[返回首页](../README.md) · [工作台操作](../scripts/workflow/工作台使用指南.md) · [MCP 工具速查](../scripts/workflow/hybrid_mcp/README.md#工具速查)

网页的「自动工作流」和 Codex 总管共用下方的协作调度逻辑。标准工作流的选模、升档与审批见[模型选择](#模型选择)。[总管交接](../skills/hybrid-workflow/references/handoff.md)关注每个对话的上下文占用，不能用整个项目的累计 Token 代替。

## 自动分工和逐级审查

[规划器](../scripts/workflow/src/hybrid_agent/planner.py) 将总目标转为工作项和前置依赖。[执行器](../scripts/workflow/src/hybrid_agent/flows.py) 验证依赖和可用模型，按分区并行执行。T1 交 T2，T2 交 T3。缺少独立审查者时暂停。模型返回的步骤不能声明工具权限或触发本机命令。

每次状态变化写入分区数据库，WebSocket 通知页面刷新。开启「跟随 AI」的页面从通知记录恢复对应的分区、对话和轮次。双栏按节点、分派次数和修订版本配对，三栏按时间查看每份原文。点「执行明细」可查看实际尝试、用量和失败原因，切到「流程图」可查看依赖和回放。

输出的 `recap` 供阅读和定位。模型在原回复中附带摘要，工作台在校验后将其与具体稿件关联。审查和返修使用正文与完整意见。缺少摘要时仍可阅读原文。已审的协作文字直接交付，文件与定时续用保留各自的确认流程。

## 模型选择

| 档位 | experiment 实验线 | creative 创作线 |
|---|---|---|
| T1 | sol | hydrogen |
| T2 | opus | neon |
| T3 | fable | carbon |

[路由器](../scripts/workflow/src/hybrid_agent/router.py) 从 YAML 加载默认链、供应商、模型名、每千 Token 输入与输出单价、上下文容量和加价阈值。示例模型名、价格和阈值均可替换，实际可用性需向服务商核实。创作线入口默认禁用，需在配置中启用并提供相应凭据。

- 起始档位按指定模型所属档位、显式档位、任务复杂度依次选择。长度至少 80 个字符或命中复杂关键词时从 T2 开始，其他任务从 T1 开始。
- 首次优先选择可用的指定模型。随后依次考虑该档覆盖项、业务线默认项、同档其他可用模型，再考虑其他档位。记录回退原因。比如实验线指定 T2=neon，当 neon 禁用而 opus 可用时选 T2:opus。
- mock 仍检查 enabled。hybrid 还检查所需凭据是否存在。models 命令不能验证授权或服务连通性。强制指定模型也可能回退，有严格供应商限制时先检查最终路由。

## 状态与执行

[AgentState](../scripts/workflow/src/hybrid_agent/state.py) 保存 thread_id、run_id、task、effective_task、route_plan、current_tier、current_model_key、escalation_history、门禁结果、审批反馈和累计用量。只跨节点传递可序列化数据，不传递携带凭据的 ResolvedModel。

1. [图](../scripts/workflow/src/hybrid_agent/graph.py) 拒绝去除首尾空白后不足 4 个字符的输入。上下文守卫按汉字和其他字符粗估 Token。正文保留完整，按当前模型加价阈值乘 CONTEXT_WARN_RATIO 预警。
2. 执行前检查工作流步数以避免异常循环。工作台只统计费用，实际额度由接口管理。真实 [Crew](../scripts/workflow/src/hybrid_agent/crews/execution_crew.py) 顺序执行分析、复审，禁用 Agent 层任务重试。任务默认总时限 180 秒。流式请求另设 15 秒连接等待和 90 秒连续无数据等待。超时后先核对已有回复和用量，再决定是否重试。
3. 复审输出 summary、key_findings、recommended_actions、confidence、risks。实际 used_tier、used_model_key、used_model 由程序覆盖。成功调用先记账，再检查置信度是否达到 CONFIDENCE_THRESHOLD（0.75）以及行动建议是否非空。
4. 抛出异常和门禁失败各计一次失败，不能双计。MAX_STEP_RETRIES 默认 2，零表示不再重试。重试时 T1 → T2 → T3，重新执行上下文守卫。已处于 T3 时根据重试设置处理。识别到 401 或无效令牌时直接熔断，不走升档。用户要求遇错停止时也停止外部批量任务。
5. 通过门禁且 REQUIRE_HUMAN_APPROVAL 为真时中断并保留 SQLite 检查点。approve 结束，revise 将反馈送回执行链并保留累计值，reject 终止。普通任务关闭审批后通过门禁即可完成。文件编辑始终要求独立确认，图的完成状态只表示稿件获批，写盘结果以 file_save 审计事件为准。每次修订可能额外计费。

## 统计与诊断

- read_usage 读取对象或字典中的 prompt_tokens / completion_tokens，也支持 input_tokens / output_tokens。缺失、无效或为零的方向按文本补估，标记“含文本估算”。不可见提示和中间轮次可能漏算。失败且无用量时无法据此断定服务商没有扣费。
- last_tokens_in、last_tokens_out 与 last_cost_usd 记录本轮。每轮费用为（输入量 × 输入单价 + 输出量 × 输出单价）÷ 1000。total_tokens_in、total_tokens_out 和 total_cost_usd 按成功返回的各轮相加，显示六位小数。mock 固定输入 320、输出 240、费用为零。
- 用量面板按单次请求计算占用，分别记录分析、执行与复核。原生 Anthropic 输入计入缓存读取和写入。对已计入缓存的 OpenAI 兼容与 CrewAI 用量，避免重复相加。缺失数据标注为估算或未知。总消耗与单次上下文占用分开显示。
- [工作台交接](../scripts/workflow/工作台使用指南.md#提前整理上下文与接续对话)在派单前估算输入和输出预留。先精简较早历史，必要时将下一项任务放进接续对话。审查保留待审原稿，返修保留意见。整理后仍预计超出窗口时，先提示拆分。加价预警单独判断，估算费用以服务商账单为准。
- 通过 inspect 查询检查点，audit 按 thread_id 汇总 JSONL。一次审批周期应有一条等待、一条恢复。修订产生新周期。只统计 execute_crew 的用量，禁止重复累加面板。审计逐条四舍五入，可能与面板累计相差末位。检查点、任务和人工反馈可能涉及隐私，保留在本机。
