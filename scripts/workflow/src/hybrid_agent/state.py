from __future__ import annotations

from typing import Any, Literal, TypedDict

from pydantic import BaseModel, Field
from .recap import Recap

TierName = Literal["T1", "T2", "T3"]
ProfileName = Literal["experiment", "creative"]
WorkflowStatus = Literal[
    "initialized",
    "planned",
    "context_checked",
    "executed",
    "awaiting_human",
    "approved",
    "degraded",
    "completed",
    "rejected",
]


class RoutePlan(BaseModel):
    profile: ProfileName = "experiment"
    complexity: Literal["simple", "complex"] = "simple"
    initial_tier: TierName = "T1"
    initial_model_key: str = "sol"
    tier_overrides: dict[str, str] = Field(default_factory=dict)
    reason: str = ""
    fallback_note: str = ""


class ExecutionArtifact(BaseModel):
    """跨出 CrewAI 节点、回写 LangGraph 状态的严格契约。"""

    summary: str = Field(..., min_length=1)
    key_findings: list[str] = Field(default_factory=list)
    recommended_actions: list[str] = Field(default_factory=list)
    confidence: float = Field(..., ge=0.0, le=1.0)
    risks: list[str] = Field(default_factory=list)
    used_tier: TierName = "T1"
    used_model_key: str = "sol"
    used_model: str = "mock"


class ChatArtifact(Recap, ExecutionArtifact):
    answer: str = Field(..., min_length=1, description='直接给用户的完整答复，按需使用 Markdown')


class EditArtifact(ExecutionArtifact):
    revised_text: str = Field(..., min_length=1, description='仅包含修改后的完整文件，不加解释或额外围栏')


class HumanDecision(BaseModel):
    decision: Literal["approve", "revise", "reject"]
    feedback: str = ""


class AgentState(TypedDict, total=False):
    run_id: str
    thread_id: str
    task: str
    effective_task: str
    file_context: str
    edit: dict[str, str]
    context: dict[str, Any]
    status: WorkflowStatus

    # 路由、跨线覆盖与升级状态
    profile: ProfileName
    forced_tier: str
    forced_model: str
    tier_overrides: dict[str, str]
    current_tier: TierName
    current_model_key: str
    route_plan: dict[str, Any]
    escalation_history: list[str]
    simulate_fail_tiers: list[str]

    # 长上下文守卫状态
    context_tokens_est: int
    input_token_budget: int
    effective_tokens_est: int
    context_guard_action: str
    context_guard_note: str

    # 步数、重试与预算
    step_count: int
    retry_count: int
    last_tokens_in: int
    last_tokens_out: int
    last_cost_usd: float
    usage_panel: str
    usage_snapshot: dict
    context_forecast: dict
    agent_contexts: list[dict]
    total_tokens_in: int
    total_tokens_out: int
    total_cost_usd: float

    # CrewAI 执行产物（仅允许结构化 JSON 落盘）
    artifact: dict[str, Any]
    quality_passed: bool
    quality_issues: list[str]

    # 人在回路与熔断信息
    human_decision: str
    human_feedback: str
    last_error: str
    circuit_breaker_tripped: bool
    final_output: str
