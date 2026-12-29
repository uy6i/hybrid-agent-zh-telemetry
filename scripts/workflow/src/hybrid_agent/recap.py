"""Optional, bounded reading aids supplied alongside the original result."""
from __future__ import annotations

from pydantic import BaseModel, Field, field_validator

from .file_input import CREDENTIAL


RECAP_RULE = (
    "先完整输出本次要求的字段，再在同一个 JSON 对象内附上本次工作的四个字段。"
    "title 是不超过15字的工作标题，summary 是100至200字的中文核心摘要，"
    "key_findings 是关键结论的字符串数组，open_questions 是待解决问题的字符串数组。"
    "每组列出最重要的1至3条，没有则用空数组。短答可从简，勿为凑字数补写事实。"
    "摘要只依据本次输出，保留关键数字、证据范围、限制和分歧，区分设想和实测。"
    "摘要不得代替完整正文，也不得写入正文。"
)


def _line(value, limit):
    if not isinstance(value, str) or CREDENTIAL.search(value):
        return ""
    text = " ".join(value.split())
    return text if len(text) <= limit else text[:limit-1].rstrip() + "…"


class Recap(BaseModel):
    # A missing or malformed presentation field must never trigger a second request.
    title: str = ""
    summary: str = ""
    key_findings: list[str] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)

    @field_validator("title", "summary", mode="before")
    @classmethod
    def clean_text(cls, value, info):
        return _line(value, 15 if info.field_name == "title" else 200)

    @field_validator("key_findings", "open_questions", mode="before")
    @classmethod
    def clean_points(cls, value):
        if isinstance(value, str):
            value = value.splitlines()
        if not isinstance(value, list):
            return []
        points = []
        for item in value:
            text = _line(item, 160)
            if text and text not in points:
                points.append(text)
            if len(points) == 3:
                break
        return points


def for_reader(data, *, secret=""):
    """Accept old summary-only records too. Never synthesize a summary from a text prefix."""
    if not isinstance(data, dict):
        return {}
    recap = Recap.model_validate(data)
    if not recap.summary:
        return {}
    if secret and any(secret in s for s in (recap.title, recap.summary, *recap.key_findings, *recap.open_questions)):
        return {}
    return recap.model_dump()
