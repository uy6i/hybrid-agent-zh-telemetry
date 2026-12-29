"""Provider-declared output capacity for protocols that require max_tokens."""
import importlib.util
import json
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

import httpx


class ProviderParameterError(ValueError):
    pass


@lru_cache(maxsize=1)
def _installed_specs():
    try:
        spec = importlib.util.find_spec("litellm")
        path = Path(spec.origin).with_name("model_prices_and_context_window_backup.json")
        rows = json.loads(path.read_text(encoding="utf8"))
        return {name:r["max_output_tokens"] for name,r in rows.items()
                if isinstance(r,dict) and r.get("max_output_tokens")}
    except (AttributeError, OSError, ValueError):
        return {}


def output_capacity(resolved):
    spec = resolved.spec
    name = spec.model.split("/",1)[-1]
    if spec.output:
        return int(spec.output)
    # Existing model pools can use the installed vendor catalog without network discovery.
    for key in (spec.model, name):
        value = _installed_specs().get(key)
        if isinstance(value,int) and value > 0:
            return value
    if resolved.api_key:
        base=(resolved.base_url or "https://api.anthropic.com").rstrip("/")
        if not base.endswith("/v1"):
            base+="/v1"
        try:
            res=httpx.get(base+"/models/"+quote(name,safe=""),
                          headers={"x-api-key":resolved.api_key,"anthropic-version":"2023-06-01"},
                          timeout=12,follow_redirects=False,trust_env=False)
            if res.status_code==200:
                data=res.json()
                for key in ("max_output_tokens","max_tokens","max_output"):
                    if isinstance(data.get(key),int) and data[key]>0:
                        return data[key]
        except (httpx.HTTPError,ValueError,AttributeError):
            pass
    raise ProviderParameterError("请在 API 配置或 models.yaml 填写此模型声明的最大输出。接口要求 max_tokens，未自动设置较低值。")
