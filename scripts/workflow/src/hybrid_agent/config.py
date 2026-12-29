from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

from hybrid_agent.context_limits import DEFAULT_FILE_BYTES

# Never discover a parent directory's .env or enable a provider implicitly.
if os.getenv("EXECUTION_MODE", "mock").strip().lower()=="hybrid" and os.getenv("PYTHON_DOTENV_DISABLED")!="1":
    load_dotenv(Path.cwd()/".env")


def _get_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    web_provider: dict | None = field(default=None, repr=False, compare=False)
    web_key: str = field(default="", repr=False, compare=False)
    execution_mode: str = os.getenv("EXECUTION_MODE", "mock").strip().lower()
    models_config_path: Path = Path(os.getenv("MODELS_CONFIG_PATH", "./models.yaml"))

    # 各厂商连接信息（models.yaml 按 api_key_env / base_url_env 动态读取，兼容旧变量名）
    openai_base_url: str = os.getenv("OPENAI_BASE_URL", os.getenv("LOCAL_LLM_BASE_URL", "https://api.openai.com/v1"))
    openai_api_key: str = os.getenv("OPENAI_API_KEY", os.getenv("LOCAL_LLM_API_KEY", ""))

    anthropic_base_url: str = os.getenv("ANTHROPIC_BASE_URL", os.getenv("CLOUD_LLM_BASE_URL", ""))
    anthropic_api_key: str = os.getenv("ANTHROPIC_API_KEY", os.getenv("CLOUD_LLM_API_KEY", ""))

    gemini_base_url: str = os.getenv("GEMINI_BASE_URL", "")
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")

    checkpoint_db_path: Path = Path(os.getenv("LANGGRAPH_CHECKPOINT_DB", "./data/checkpoints.sqlite"))
    audit_log_path: Path = Path(os.getenv("AUDIT_LOG_PATH", "./data/audit.jsonl"))

    # Legacy arguments are accepted for callers restoring an old configuration, never enforced.
    max_cost_usd: float | None = None
    max_step_retries: int = int(os.getenv("MAX_STEP_RETRIES", "2"))
    max_graph_steps: int = int(os.getenv("MAX_GRAPH_STEPS", "16"))
    crew_timeout_seconds: int = int(os.getenv("CREW_TIMEOUT_SECONDS", "90"))
    confidence_threshold: float = float(os.getenv("CONFIDENCE_THRESHOLD", "0.75"))
    context_warn_ratio: float = float(os.getenv("CONTEXT_WARN_RATIO", "0.80"))
    max_file_bytes: int = int(os.getenv("MAX_FILE_BYTES", str(DEFAULT_FILE_BYTES)))
    max_context_chars_in_node: int = 0
    require_human_approval: bool = _get_bool("REQUIRE_HUMAN_APPROVAL", True)

    def ensure_dirs(self) -> None:
        self.checkpoint_db_path.parent.mkdir(parents=True, exist_ok=True)
        self.audit_log_path.parent.mkdir(parents=True, exist_ok=True)

    def get_env_value(self, var_name: str) -> str:
        fallback_map = {
            "OPENAI_API_KEY": self.openai_api_key,
            "OPENAI_BASE_URL": self.openai_base_url,
            "ANTHROPIC_API_KEY": self.anthropic_api_key,
            "ANTHROPIC_BASE_URL": self.anthropic_base_url,
            "GEMINI_API_KEY": self.gemini_api_key,
            "GEMINI_BASE_URL": self.gemini_base_url,
        }
        return (os.getenv(var_name) or fallback_map.get(var_name, "")).strip()


def get_settings() -> Settings:
    settings = Settings()
    if settings.execution_mode not in {"mock", "hybrid"}:
        raise ValueError("EXECUTION_MODE 只支持 mock 或 hybrid。")
    settings.ensure_dirs()
    return settings
