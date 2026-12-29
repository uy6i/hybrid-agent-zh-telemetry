from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values

from hybrid_agent.context_limits import DEFAULT_FILE_BYTES

_PROJECT_FILE = Path.cwd() / ".env"
_OFF = os.getenv("PYTHON_DOTENV_DISABLED", "").lower() in ("1", "true", "yes", "t", "y", "on")
# Never search ancestor directories or inject project secrets into the process.
_LIVE = os.getenv("EXECUTION_MODE", "mock").strip().lower() == "hybrid"
_PROJECT = {} if _OFF or not _LIVE or os.getenv("HYBRID_MOCK_ONLY")=="1" or not _PROJECT_FILE.is_file() else dotenv_values(
    _PROJECT_FILE, encoding="utf-8-sig", interpolate=False
)
_ORIGINS = {
    "OPENAI": ("https://api.openai.com/v1", "LOCAL_LLM"),
    "ANTHROPIC": ("https://api.anthropic.com", "CLOUD_LLM"),
    "GEMINI": ("", None),
}


def _option(name, default=None):
    # Preserve environment overrides for non-credential settings.
    return os.environ.get(name, _PROJECT.get(name) or default)


def _pair(provider):
    """Select a whole URL/key pair. Never borrow a field from another source."""
    default, legacy = _ORIGINS[provider]
    for source in (_PROJECT, os.environ):
        for prefix in (provider, legacy):
            if not prefix:
                continue
            host, key = prefix+"_BASE_URL", prefix+"_API_KEY"
            if host not in source and key not in source:
                continue
            base=(source.get(host) or "").strip()
            token=(source.get(key) or "").strip()
            if not base and source is _PROJECT and token and os.environ.get(host):
                # A partial file and a different host in the shell are ambiguous.
                return default, ""
            return base or default, token
    return default, ""


def _get_bool(name: str, default: bool) -> bool:
    raw = _option(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    web_provider: dict | None = field(default=None, repr=False, compare=False)
    web_key: str = field(default="", repr=False, compare=False)
    api_effort: str = "auto"
    api_target: str = ""
    output_request: int | None = None
    execution_mode: str = _option("EXECUTION_MODE", "mock").strip().lower()
    models_config_path: Path = Path(_option("MODELS_CONFIG_PATH", "./models.yaml"))

    # Explicit settings, if supplied, are also one pair.
    openai_base_url: str = ""
    openai_api_key: str = field(default="", repr=False)
    anthropic_base_url: str = ""
    anthropic_api_key: str = field(default="", repr=False)
    gemini_base_url: str = ""
    gemini_api_key: str = field(default="", repr=False)

    checkpoint_db_path: Path = Path(_option("LANGGRAPH_CHECKPOINT_DB", "./data/checkpoints.sqlite"))
    audit_log_path: Path = Path(_option("AUDIT_LOG_PATH", "./data/audit.jsonl"))

    # Legacy arguments are accepted for callers restoring an old configuration, never enforced.
    max_cost_usd: float | None = None
    max_step_retries: int = int(_option("MAX_STEP_RETRIES", "2"))
    max_graph_steps: int = int(_option("MAX_GRAPH_STEPS", "16"))
    crew_timeout_seconds: int = int(_option("CREW_TIMEOUT_SECONDS", "90"))
    # The legacy Crew setting remains the fallback for the idle budget, not
    # a 90-second ceiling on long requests which continue to deliver events.
    connect_timeout_seconds: float = float(_option("HYBRID_CONNECT_TIMEOUT_SECONDS", "15"))
    idle_timeout_seconds: float = float(_option("HYBRID_IDLE_TIMEOUT_SECONDS", str(crew_timeout_seconds)))
    total_timeout_seconds: float = float(_option("HYBRID_TOTAL_TIMEOUT_SECONDS", str(max(180,crew_timeout_seconds))))
    confidence_threshold: float = float(_option("CONFIDENCE_THRESHOLD", "0.75"))
    context_warn_ratio: float = float(_option("CONTEXT_WARN_RATIO", "0.80"))
    max_file_bytes: int = int(_option("MAX_FILE_BYTES", str(DEFAULT_FILE_BYTES)))
    max_context_chars_in_node: int = 0
    require_human_approval: bool = _get_bool("REQUIRE_HUMAN_APPROVAL", True)

    def ensure_dirs(self) -> None:
        self.checkpoint_db_path.parent.mkdir(parents=True, exist_ok=True)
        self.audit_log_path.parent.mkdir(parents=True, exist_ok=True)

    def _provider(self, provider: str) -> tuple[str, str]:
        base = getattr(self, provider.lower()+"_base_url").strip()
        key = getattr(self, provider.lower()+"_api_key").strip()
        if base or key:
            return base or _ORIGINS[provider][0], key
        return _pair(provider)

    def get_env_value(self, var_name: str) -> str:
        for provider, (_, legacy) in _ORIGINS.items():
            for prefix in (provider, legacy):
                if prefix and var_name in (prefix+"_BASE_URL",prefix+"_API_KEY"):
                    base,key=self._provider(provider)
                    return base if var_name.endswith("_BASE_URL") else key
        return (_PROJECT.get(var_name, os.getenv(var_name)) or "").strip()

    def connection_pair(self, base_name: str, key_name: str) -> tuple[str, str]:
        for provider, (_, legacy) in _ORIGINS.items():
            for prefix in (provider, legacy):
                if prefix and (base_name,key_name)==(prefix+"_BASE_URL",prefix+"_API_KEY"):
                    return self._provider(provider)
        # A custom entry in models.yaml may also use custom variable names.
        source = _PROJECT if base_name in _PROJECT or key_name in _PROJECT else os.environ
        host = (source.get(base_name) or "").strip()
        key = (source.get(key_name) or "").strip()
        if source is _PROJECT and base_name and not host and os.getenv(base_name):
            return "", ""
        return host, key


def get_settings() -> Settings:
    settings = Settings()
    if settings.execution_mode not in {"mock", "hybrid"}:
        raise ValueError("EXECUTION_MODE 只支持 mock 或 hybrid。")
    settings.ensure_dirs()
    return settings
