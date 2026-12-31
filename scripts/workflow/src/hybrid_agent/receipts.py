"""Validate model output separately from transport completion and token accounting."""
import json
import re

from pydantic import ValidationError
from .file_input import CREDENTIAL
from .telemetry import read_usage


class ReceiptError(Exception):
    """Only safe diagnostic fields are persisted. Never put the provider payload in str(exc)."""

    def __init__(self, kind, message, *, status_code=None):
        super().__init__(message)
        self.kind = kind
        self.status_code = status_code
        self.text = ""
        self.usage = {}
        self.meta = {"kind":kind, "complete":False}
        if status_code is not None:
            self.meta["http"] = status_code

    def capture(self, text, usage, *, complete, secret="", **extra):
        self.usage = usage
        self.meta.update(complete=complete, characters=len(text), **extra)
        if text and (self.kind=="sensitive" or CREDENTIAL.search(text) or (secret and secret in text)):
            self.meta["withheld"] = True
            self.text = ""
        else:
            self.text = text
        return self

    def accounting(self, router, key, prompt):
        if not self.text and not any(self.usage.get(k) for k in
                ("prompt_tokens","input_tokens","completion_tokens","output_tokens",
                 "cache_read_input_tokens","cache_creation_input_tokens")):
            return None
        inc, out, source = read_usage(self.usage, prompt, self.text, router.estimate_tokens)
        if not self.text and not (self.usage.get("output_tokens") or self.usage.get("completion_tokens")):
            out=0
            source="仅有部分用量"
        return dict(incoming=inc, outgoing=out, cost=router.estimate_cost(key,inc,out), usage_source=source)


class DeadlineError(ReceiptError, TimeoutError):
    pass


def _unique(items):
    result={}
    for key, value in items:
        if key in result:
            raise ValueError("duplicate JSON field")
        result[key]=value
    return result


def decode_object(text):
    """Accept one JSON document only. Never select a verdict embedded in prose."""
    raw=text.strip().lstrip("\ufeff").strip()
    fence=re.fullmatch(r"\x60{3}(?:json)?\s*(.*?)\s*\x60{3}",raw,re.S|re.I)
    if fence:
        raw=fence.group(1)
    try:
        value=json.loads(raw,object_pairs_hook=_unique)
    except (ValueError, RecursionError):
        raise ReceiptError("invalid_json","回复不是单个有效 JSON 对象，或含重复字段。") from None
    if not isinstance(value,dict):
        raise ReceiptError("invalid_fields","回复顶层必须是 JSON 对象。")
    return value


def validate(text, schema, *, review=False, secret=""):
    if not text.strip():
        raise ReceiptError("empty_text","接口未返回可见正文。")
    if CREDENTIAL.search(text) or (secret and secret in text):
        raise ReceiptError("sensitive","回复疑似含凭据，已隐藏。")
    value=decode_object(text)
    normalized=False
    if review:
        comments=value.get("comments")
        # Convert presentation differences only. A missing or ambiguous verdict stays blocked.
        if isinstance(comments,list) and comments and all(isinstance(s,str) and s.strip() for s in comments):
            value["comments"]="\n".join(s.strip() for s in comments)
            normalized=True
        elif isinstance(comments,dict) and comments and all(
                k.strip() and k.lower() not in ("result","verdict","decision","结论","判定")
                and isinstance(v,str) and v.strip() for k,v in comments.items()):
            value["comments"]="\n".join(k.strip()+"："+v.strip() for k,v in comments.items())
            normalized=True
        if isinstance(value.get("comments"),str):
            value["comments"]=value["comments"].strip()
    try:
        obj=schema.model_validate(value)
    except ValidationError as exc:
        fields=sorted({loc[0] for e in exc.errors(include_input=False,include_url=False)
                       if (loc:=e.get("loc")) and loc[0] in schema.model_fields})
        field_text="、".join(fields) or "必填字段"
        error=ReceiptError("invalid_fields",f"回复字段不符合要求（{field_text}），未通过结构校验。")
        error.meta["fields"]=fields
        raise error from None
    for name in ("answer","comments"):
        if name in schema.model_fields and isinstance(getattr(obj,name,None),str):
            candidate=getattr(obj,name)
            if not candidate.strip():
                raise ReceiptError("invalid_fields",f"{name} 不能为空。")
            if CREDENTIAL.search(candidate) or (secret and secret in candidate):
                raise ReceiptError("sensitive","回复疑似含凭据，已隐藏。")
    return obj,normalized
