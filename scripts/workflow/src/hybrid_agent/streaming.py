"""Read visible text only. Timeouts and terminal markers are independent."""
import asyncio
import json
import math
from dataclasses import dataclass

import httpx
from pydantic_core import from_json

from .receipts import ReceiptError, DeadlineError


class Stopped(Exception):
    pass


@dataclass(frozen=True)
class Limits:
    connect: float
    idle: float
    total: float

    def __post_init__(self):
        if any(not math.isfinite(x) or x<=0 for x in (self.connect,self.idle,self.total)):
            raise ValueError("请求时限必须是有限正数。")

    @classmethod
    def configured(cls,settings):
        return cls(settings.connect_timeout_seconds,settings.idle_timeout_seconds,settings.total_timeout_seconds)

    def http(self):
        return httpx.Timeout(min(self.idle,self.total),connect=min(self.connect,self.total))


class StreamReader:
    def __init__(self,anth,limits,clock,emit,cancel):
        self.anth=anth
        self.limits=limits
        self.clock=clock
        self.emit=emit
        self.cancel=cancel
        self.start=self.last=clock()
        self.first=None
        self.last_emit=-math.inf
        self.text=""
        self.usage={}
        self.finished=False
        self.reason=""

    def check(self):
        if self.cancel and self.cancel.is_set():
            raise Stopped()
        now=self.clock()
        if now-self.start>=self.limits.total:
            raise TimeoutError()
        self.last=now
        return now

    def add_usage(self,usage):
        if not isinstance(usage,dict):
            return
        for key in ("input_tokens","output_tokens","prompt_tokens","completion_tokens",
                    "cache_read_input_tokens","cache_creation_input_tokens"):
            count=usage.get(key)
            if type(count) is int and count>=0:
                self.usage[key]=max(self.usage.get(key,0),count)

    def add(self,part):
        if not isinstance(part,str):
            raise ReceiptError("protocol","模型正文的传输格式不兼容。")
        if not part:
            return
        self.text+=part
        if self.first is None:
            self.first=round(self.last-self.start,3)
        if self.emit and self.last-self.last_emit>=.14:
            self.last_emit=self.last
            try:
                partial=from_json(self.text.strip().removeprefix(chr(96)*3+"json").strip(),
                                  allow_partial="trailing-strings")
                if isinstance(partial,dict) and isinstance(partial.get("answer"),str):
                    self.emit(partial["answer"])
            except ValueError:
                pass

    def packet(self,raw,single=False):
        # HTTPX tracks idle time per socket read. A full line may span many
        # healthy reads, and the time spent connecting isn't read inactivity.
        self.check()
        if not single:
            if not raw.startswith("data:"):
                return
            raw=raw[5:].strip()
            if raw=="[DONE]":
                self.finished=True
                return
            if not raw:
                return
        try:
            data=json.loads(raw)
            if not isinstance(data,dict):
                raise TypeError()
            self.add_usage(data.get("usage"))
            if data.get("error") or data.get("type")=="error":
                raise ReceiptError("upstream_event","上游在传输中返回错误事件。")
            if self.anth:
                self.add_usage((data.get("message") or {}).get("usage"))
                delta=data.get("delta") or {}
                if single:
                    for block in data.get("content",[]):
                        if block.get("type","text")=="text":
                            self.add(block.get("text",""))
                elif delta.get("type")=="text_delta":
                    self.add(delta.get("text",""))
                self.reason=delta.get("stop_reason") or data.get("stop_reason") or self.reason
                self.finished=single or data.get("type")=="message_stop"
            else:
                if data.get("choices"):
                    choice=data["choices"][0]
                    part=choice.get("message" if single else "delta") or {}
                    self.add(part.get("content") or "")
                    self.reason=choice.get("finish_reason") or self.reason
                self.finished=single
        except (ValueError,KeyError,TypeError,IndexError,AttributeError,RecursionError):
            raise ReceiptError("protocol","接口响应或流式数据包格式异常。") from None

    def result(self):
        if self.reason in ("length","max_tokens","model_context_window_exceeded"):
            raise ReceiptError("output_limit","回复达到输出或上下文上限，内容可能不完整。")
        if self.reason in ("content_filter","refusal","tool_calls","tool_use","pause_turn"):
            raise ReceiptError("stop_reason","模型提前停止，未交付完整正文。")
        if not self.finished and not (not self.anth and self.reason=="stop"):
            raise ReceiptError("stream_cut","数据流提前结束，未收到完成标记。")
        if not self.text.strip():
            raise ReceiptError("empty_text","接口已结束但未返回可见正文。")
        return self.text,self.usage


def classify(exc,limits):
    if isinstance(exc,ReceiptError):
        return exc
    if isinstance(exc,httpx.HTTPStatusError):
        code=exc.response.status_code
        desc={401:"鉴权失败",403:"访问受限",429:"频率或额度受限",502:"上游网关异常",503:"服务暂不可用",504:"网关超时"}
        return ReceiptError("http",f"HTTP {code} · {desc.get(code,'接口拒绝请求')}。",status_code=code)
    if isinstance(exc,httpx.ConnectTimeout):
        return DeadlineError("connect_timeout",f"连接超时，{limits.connect:g} 秒内未建立连接。")
    if isinstance(exc,httpx.ReadTimeout):
        return DeadlineError("idle_timeout",f"接收超时，连续 {limits.idle:g} 秒未收到数据。")
    if isinstance(exc,(httpx.WriteTimeout,httpx.PoolTimeout)):
        return DeadlineError("send_timeout","发送请求或等待连接池超时。")
    if isinstance(exc,(TimeoutError,asyncio.TimeoutError)):
        return DeadlineError("total_timeout",f"请求达到 {limits.total:g} 秒总时限。")
    if isinstance(exc,httpx.ConnectError):
        return ReceiptError("connect","无法连接模型接口。")
    return ReceiptError("network","网络连接或响应传输中断。")


async def _fetch(reader,url,headers,data,transport):
    # A real wall deadline also interrupts an otherwise silent socket. Per-read
    # timeouts alone cannot bound an endless stream of heartbeat packets.
    async with httpx.AsyncClient(timeout=reader.limits.http(),trust_env=False,
                                 follow_redirects=False,transport=transport) as client:
        reader.start=reader.last=reader.clock()
        async with asyncio.timeout(reader.limits.total):
            reader.check()
            async with client.stream("POST",url,headers=headers,json=data) as response:
                response.raise_for_status()
                if "application/json" in response.headers.get("content-type",""):
                    reader.packet(await response.aread(),True)
                else:
                    async for line in response.aiter_lines():
                        reader.packet(line)
                        if reader.finished:
                            break


def _injected(reader,url,headers,data,transport):
    # Existing offline replay tools inject synchronous byte streams.
    with httpx.Client(timeout=reader.limits.http(),trust_env=False,
                      follow_redirects=False,transport=transport) as client:
        reader.start=reader.last=reader.clock()
        reader.check()
        with client.stream("POST",url,headers=headers,json=data) as response:
            response.raise_for_status()
            if "application/json" in response.headers.get("content-type",""):
                reader.packet(response.read(),True)
            else:
                for line in response.iter_lines():
                    reader.packet(line)
                    if reader.finished:
                        break


def read(url,headers,data,anth,timeout,emit,cancel,transport,clock,secret):
    limits=timeout if isinstance(timeout,Limits) else Limits(min(timeout,15),timeout,timeout)
    reader=StreamReader(anth,limits,clock,emit,cancel)
    try:
        reader.check()
        if isinstance(transport,httpx.BaseTransport):
            _injected(reader,url,headers,data,transport)
        else:
            asyncio.run(_fetch(reader,url,headers,data,transport))
        return reader.result()
    except (ReceiptError,httpx.HTTPError,TimeoutError,asyncio.TimeoutError) as exc:
        failure=classify(exc,limits)
        raise failure.capture(reader.text,reader.usage,complete=reader.finished,secret=secret,
                              first_text=reader.first,seconds=round(clock()-reader.start,3)) from None
