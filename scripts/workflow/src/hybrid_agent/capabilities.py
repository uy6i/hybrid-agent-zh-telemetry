"""Provider-declared output capacity for protocols that require max_tokens."""
import importlib.util
import json
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

import httpx


class ProviderParameterError(ValueError):
    pass


# The output ceiling includes reasoning where the provider accounts for it.
# It is independent of effort. Only send fields supported by the selected protocol.
CLAUDE_LEVELS=("low","medium","high","xhigh","max")
API_LEVELS=("none",*CLAUDE_LEVELS)
CLI_LEVELS=("low","medium","high","xhigh","max","ultra")
PROFILES={
    "gpt-6.2-sol": ("openai",CLAUDE_LEVELS,"medium",128000,1050000),
    "gpt-6.1-terra": ("openai",API_LEVELS,"medium",128000,1050000),
    "gpt-6-luna": ("openai",API_LEVELS,"medium",128000,1050000),
    "claude-opus-5-6": ("anthropic",CLAUDE_LEVELS,"medium",128000,1000000),
    "claude-opus-5-5": ("anthropic",CLAUDE_LEVELS,"medium",128000,1000000),
    "claude-fable-5-2": ("anthropic",CLAUDE_LEVELS,"high",128000,1000000),
    "gemini-4-hydrogen": ("gemini",CLAUDE_LEVELS[:4],"",65536,1048576),
    "gemini-4-neon": ("gemini",CLAUDE_LEVELS[:4],"",65536,1048576),
    "gemini-4-carbon": ("gemini",CLAUDE_LEVELS[:3],"",65536,1048576),
}


def profile(provider,model):
    p=PROFILES.get(model.split("/",1)[-1])
    return p if p and p[0]==provider else None


def model_limits(spec,settings,config):
    p=profile(spec.provider,spec.model)
    levels=tuple(config.get("efforts") or (p[1] if p else ()))
    base=config.get("effort","auto")
    if base=="auto":
        base=p[2] if p else ""
    output=spec.output or (p[3] if p else None)
    if output is not None and (type(output) is not int or output<=0 or (p and output>p[3])):
        raise ProviderParameterError(f"{spec.key} 的最大输出超出模型范围。")
    if (any(k not in (p[1] if p else API_LEVELS) for k in levels)
            or (base and base not in levels)):
        raise ProviderParameterError(f"{spec.key} 的推理档位设置无效。")
    limits=config.get("effort_outputs") or {}
    if not isinstance(limits,dict) or any(k not in levels or type(v) is not int or v<1
            or (output and v>output) for k,v in limits.items()):
        raise ProviderParameterError(f"{spec.key} 的分档最大输出无效。")
    # A single-model override leaves reviewers and fallback models on their own defaults.
    selected=not settings.api_target or spec.key==settings.api_target
    level=settings.api_effort if selected and settings.api_effort!="auto" and levels else base
    requested=settings.output_request if selected else None
    if level not in levels:
        level=base
    ceiling=limits.get(level,output)
    return replace(spec,effort=level,efforts=levels,output=ceiling,
                   effort_outputs={k:limits.get(k,output) for k in levels},
                   requested_output=requested)


def request_options(settings,effort="auto",output=None,target=""):
    if effort not in ("auto",*API_LEVELS):
        raise ProviderParameterError("请选择支持的推理强度。")
    if output in (None,""):
        output=None
    elif not str(output).isascii() or not str(output).isdigit() or len(str(output))>9 or int(output)<1:
        raise ProviderParameterError("最大输出必须为正整数。")
    return replace(settings,api_effort=effort,output_request=int(output) if output else None,
                   api_target=target)


def validate_request(router):
    opts=router.settings
    if opts.api_target and opts.api_target in router.models:
        models=[router.models[opts.api_target]]
    else:
        models=[s for s in router.models.values() if s.enabled and s.provider in ("openai","anthropic")]
    if opts.api_effort!="auto" and (not models or any(opts.api_effort not in m.efforts for m in models)):
        raise ProviderParameterError("当前模型不支持这个推理强度，请指定兼容的模型或使用自动。")
    for m in models:
        if opts.output_request and m.output and opts.output_request>m.output:
            raise ProviderParameterError(f"{m.key} 当前档位的最大输出为 {m.output} Token。")


def output_for(spec):
    requested=getattr(spec,"requested_output",None)
    p=profile(spec.provider,spec.model)
    limit=getattr(spec,"output",None) or (p[3] if p else None)
    if requested and limit and requested>limit:
        raise ProviderParameterError(f"最大输出不得超过 {limit} Token。")
    return requested or limit


def parameters(resolved):
    spec=resolved.spec
    level=getattr(spec,"effort","")
    limit=output_for(spec)
    fields={}
    if spec.provider=="anthropic":
        fields["max_tokens"]=limit or output_capacity(resolved)
        if level:
            fields["output_config"]={"effort":level}
    elif spec.provider=="openai":
        if limit:
            fields["max_completion_tokens"]=limit
        if level:
            fields["reasoning_effort"]=level
    elif spec.provider=="gemini":
        if limit:
            fields["max_output_tokens"]=limit
        if level:
            fields["thinking_config"]={"thinking_level":level.upper()}
    return fields


def response_text(data,anthropic):
    if not anthropic:
        return data["choices"][0]["message"]["content"]
    # A thinking/signature block may precede one or more visible text blocks.
    text="".join(x.get("text","") for x in data["content"] if x.get("type","text")=="text")
    if not text:
        raise ProviderParameterError("模型未返回可见正文，请检查输出余量和推理强度。")
    return text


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
    p=profile(getattr(spec,"provider","anthropic"),spec.model)
    if p:
        return p[3]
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
