from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from hybrid_agent.config import Settings
from hybrid_agent.capabilities import model_limits, output_for, validate_request
from hybrid_agent.context_limits import estimate_tokens, input_budget
from hybrid_agent.state import ProfileName, RoutePlan, TierName

TIER_ORDER: list[TierName] = ["T1", "T2", "T3"]

COMPLEX_KEYWORDS = (
    "架构",
    "方案",
    "对比",
    "权衡",
    "重构",
    "风险",
    "审计",
    "多步",
    "策略",
    "长篇",
    "大纲",
    "design",
    "architecture",
    "tradeoff",
    "audit",
    "strategy",
)


@dataclass(frozen=True)
class ModelSpec:
    key: str
    tier: TierName
    provider: str
    model: str
    base_url_env: str
    api_key_env: str
    price_in_per_1k: float
    price_out_per_1k: float
    context_window: int
    context_cliff_tokens: int
    enabled: bool
    notes: str = ""
    output: int | None = None
    effort: str = ""
    efforts: tuple[str,...] = ()
    effort_outputs: dict | None = None
    requested_output: int | None = None


@dataclass(frozen=True)
class ResolvedModel:
    spec: ModelSpec
    base_url: str
    api_key: str = field(repr=False)
    fallback_note: str = ""


class HybridRouter:
    """从 models.yaml 加载 T1/T2/T3 × 多场景模型池，支持同层级/跨线自由切换与缺 Key 自动回退。"""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.models: dict[str, ModelSpec] = {}
        self.profiles: dict[str, dict[str, Any]] = {}
        if settings.web_provider:
            # 一个连接是独立的模型池，禁止将用户的请求回退到别的服务商。
            provider = settings.web_provider["protocol"]
            for row in settings.web_provider["models"]:
                key = row["id"]
                self.models[key] = ModelSpec(
                    key=key, tier=row["tier"], provider=provider, model=provider + "/" + key,
                    base_url_env="", api_key_env="", price_in_per_1k=row["price_in"]/1000,
                    price_out_per_1k=row["price_out"]/1000, context_window=row["window"],
                    context_cliff_tokens=row["cliff"], enabled=True, output=row.get("output"),
                )
                self.models[key]=model_limits(self.models[key],settings,row)
        else:
            self._load_config(settings.models_config_path)
        validate_request(self)

    def _load_config(self, path: Path) -> None:
        if not path.exists():
            raise FileNotFoundError(f"未找到模型池配置文件: {path}")
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        self.profiles = raw.get("profiles", {})
        for key, item in (raw.get("models") or {}).items():
            self.models[key] = ModelSpec(
                key=key,
                tier=item["tier"],
                provider=item["provider"],
                model=item["model"],
                base_url_env=item.get("base_url_env", ""),
                api_key_env=item.get("api_key_env", ""),
                price_in_per_1k=float(item.get("price_in_per_1k", 0.0)),
                price_out_per_1k=float(item.get("price_out_per_1k", 0.0)),
                context_window=int(item.get("context_window", 1000000)),
                context_cliff_tokens=int(item.get("context_cliff_tokens", 1000000)),
                enabled=bool(item.get("enabled", True)),
                notes=str(item.get("notes", "")), output=item.get("max_output_tokens"),
            )
            self.models[key]=model_limits(self.models[key],self.settings,item)

    def is_available(self, model_key: str) -> tuple[bool, str]:
        spec = self.models.get(model_key)
        if spec is None:
            return False, f"模型 '{model_key}' 未在 models.yaml 中定义"
        if not spec.enabled:
            return False, f"模型 '{model_key}' 当前在 models.yaml 中处于预留/未启用状态"
        if self.settings.execution_mode != "mock" and not self.settings.web_provider:
            api_key = self.settings.get_env_value(spec.api_key_env)
            if not api_key:
                return False, f"缺少环境变量 {spec.api_key_env}"
        return True, ""

    def _first_available_in_tier(self, tier: TierName, preferred_keys: list[str]) -> ModelSpec | None:
        # 先按偏好顺序找
        for k in preferred_keys:
            ok, _ = self.is_available(k)
            if ok:
                return self.models[k]
        # 再在同档位里兜底找任一可用模型（实现跨线自动补位）
        for spec in self.models.values():
            if spec.tier == tier:
                ok, _ = self.is_available(spec.key)
                if ok:
                    return spec
        return None

    def pick_model(
        self,
        *,
        profile: ProfileName,
        tier: TierName,
        tier_overrides: dict[str, str] | None = None,
        forced_model: str = "",
    ) -> ResolvedModel:
        overrides = tier_overrides or {}
        notes: list[str] = []

        # 若用户显式强制指定了某个模型 key（例如 --model neon）
        if forced_model:
            ok, reason = self.is_available(forced_model)
            if ok:
                spec = self.models[forced_model]
                return self._build_resolved(spec, "")
            notes.append(f"指定的模型 '{forced_model}' 不可用（{reason}），自动在 {tier} 档寻找替代模型")

        chain = (self.profiles.get(profile) or {}).get("default_chain", {})
        override_key = overrides.get(tier, "").strip()
        default_key = str(chain.get(tier, "")).strip()

        preferred: list[str] = []
        if override_key:
            preferred.append(override_key)
        if default_key and default_key not in preferred:
            preferred.append(default_key)

        chosen = self._first_available_in_tier(tier, preferred)
        if chosen is None:
            # 最终跨档兜底：任意可用模型
            for spec in self.models.values():
                ok, _ = self.is_available(spec.key)
                if ok:
                    chosen = spec
                    notes.append(f"{tier} 档暂无可用模型，临时跨档回退至 {spec.key}")
                    break

        if chosen is None:
            raise RuntimeError("models.yaml 中没有任何可用模型，请检查 enabled 与 API Key 配置。")

        if override_key and chosen.key != override_key:
            _, reason = self.is_available(override_key)
            notes.append(f"跨线指定的 {tier}={override_key} 不可用（{reason}），已自动回退到同档 {chosen.key}")
        elif default_key and chosen.key != default_key and not override_key:
            _, reason = self.is_available(default_key)
            notes.append(f"{profile} 线默认 {tier}={default_key} 暂未启用（{reason}），已自动切到同档 {chosen.key}")

        return self._build_resolved(chosen, "；".join(notes))

    def _build_resolved(self, spec: ModelSpec, fallback_note: str) -> ResolvedModel:
        if self.settings.web_provider:
            return ResolvedModel(spec, self.settings.web_provider["url"], self.settings.web_key, fallback_note)
        base_url,api_key=self.settings.connection_pair(spec.base_url_env,spec.api_key_env)
        return ResolvedModel(spec=spec, base_url=base_url, api_key=api_key, fallback_note=fallback_note)

    def plan_initial(
        self,
        *,
        task: str,
        profile: ProfileName,
        forced_tier: str = "",
        forced_model: str = "",
        tier_overrides: dict[str, str] | None = None,
    ) -> RoutePlan:
        normalized = task.lower()
        is_complex = len(task) >= 80 or any(kw in normalized for kw in COMPLEX_KEYWORDS)
        complexity = "complex" if is_complex else "simple"

        if forced_model and forced_model in self.models:
            tier: TierName = self.models[forced_model].tier
            reason = f"用户显式指定模型 {forced_model} ({tier})"
        elif forced_tier in TIER_ORDER:
            tier = forced_tier  # type: ignore[assignment]
            reason = f"用户显式指定起始档位 {tier}"
        elif is_complex:
            tier = "T2"
            reason = "任务偏复杂，直接从 T2 中坚档起步，必要时自动升 T3 兜底"
        else:
            tier = "T1"
            reason = "任务轻量明确，从 T1 主力省钱档起步，失败时自动升 T2 → T3"

        resolved = self.pick_model(
            profile=profile,
            tier=tier,
            tier_overrides=tier_overrides,
            forced_model=forced_model,
        )
        return RoutePlan(
            profile=profile,
            complexity=complexity,
            initial_tier=resolved.spec.tier,
            initial_model_key=resolved.spec.key,
            tier_overrides=dict(tier_overrides or {}),
            reason=reason,
            fallback_note=resolved.fallback_note,
        )

    @staticmethod
    def next_tier(current_tier: TierName) -> TierName | None:
        idx = TIER_ORDER.index(current_tier)
        if idx + 1 < len(TIER_ORDER):
            return TIER_ORDER[idx + 1]
        return None

    estimate_tokens = staticmethod(estimate_tokens)

    def estimate_cost(self, model_key: str, tokens_in: int, tokens_out: int) -> float:
        spec = self.models.get(model_key)
        if spec is None:
            return 0.0
        return (tokens_in / 1000.0) * spec.price_in_per_1k + (tokens_out / 1000.0) * spec.price_out_per_1k

    def summary_table(self) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for spec in self.models.values():
            ok, reason = self.is_available(spec.key)
            rows.append(
                {
                    "key": spec.key,
                    "tier": spec.tier,
                    "provider": spec.provider,
                    "model": spec.model,
                    "enabled": spec.enabled,
                    "available": ok,
                    "status_note": "可用" if ok else reason,
                    "price_in_1m": round(spec.price_in_per_1k * 1000, 2),
                    "price_out_1m": round(spec.price_out_per_1k * 1000, 2),
                    "context_window": spec.context_window, "input_budget": spec.context_window,  # legacy clients only
                    "context_cliff_tokens": spec.context_cliff_tokens,
                    "effort":spec.effort,"efforts":list(spec.efforts),
                    "max_output_tokens":output_for(spec),"effort_outputs":spec.effort_outputs,
                }
            )
        return rows
