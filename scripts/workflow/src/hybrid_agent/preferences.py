"""本机网页的跨分区设置。只把非敏感连接信息交给浏览器。"""
import os
import json
import math
import re
import sqlite3
import threading
import uuid
from dataclasses import replace
from urllib.parse import urlsplit

import httpx

from hybrid_agent.file_input import CREDENTIAL, FileInputError


def check(ok, message):
    if not ok:
        raise FileInputError(message)


def protect(value, binding, *, read=False):
    try:
        import win32crypt
        if read:
            return win32crypt.CryptUnprotectData(value, binding, None, None, 1)[1].decode()
        return win32crypt.CryptProtectData(value.encode(), "Hybrid API", binding, None, None, 1)
    except Exception:
        raise FileInputError("无法使用当前 Windows 账户的密钥保护，请检查 pywin32 或重新输入密钥。") from None


def endpoint(form):
    url = form.get("url", "").strip().rstrip("/")
    protocol = form.get("protocol")
    check(protocol in ("openai", "anthropic"), "请选择接口协议。")
    try:
        u = urlsplit(url)
        port = u.port
    except ValueError:
        raise FileInputError("API 地址无效。") from None
    check(u.hostname and u.scheme == "https" and not u.username and not u.password
          and not u.query and not u.fragment and not CREDENTIAL.search(url)
          and not re.search(r"[\s\\?#@]", url) and port != 0, "请填写 HTTPS 基础地址，不要附带密钥或查询参数。")
    check(not url.endswith(("/messages","/chat/completions","/models","/responses")),
          "请填写基础地址，去掉末尾的聊天或模型列表路径。")
    if protocol == "anthropic":
        url = url.removesuffix("/v1")
    return protocol, url


def number(value, low, high, name, kind=float):
    try:
        n = kind(value)
    except (TypeError, ValueError, OverflowError):
        raise FileInputError("请检查" + name) from None
    check(low <= n <= high and math.isfinite(n), f"{name}须在 {low} 至 {high} 之间。")
    return n


def models_for(form):
    from .capabilities import profile,API_LEVELS,CLAUDE_LEVELS
    try:
        data = json.loads(form["models"])
    except (ValueError, KeyError):
        raise FileInputError("请添加模型。") from None
    check(isinstance(data, list) and 1 <= len(data) <= 100, "每个连接可添加 1 至 100 个模型。")
    models = []
    for row in data:
        name = row["id"].strip()
        check(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_./:@+-]{0,179}", name)
              and not CREDENTIAL.search(name) and ".." not in name, "请检查模型 ID。")
        check(not any(m["id"] == name for m in models), "模型 ID 重复。")
        check(row["tier"] in ("T1","T2","T3"), "请检查档位。")
        window = number(row["window"], 100, 10000000, "上下文窗口", int)
        output = row.get("output")
        check(not output or str(output).isdigit() and int(output)>0, "输出能力需为正整数。")
        protocol=form.get("protocol","openai")
        p=profile(protocol,name)
        if p:
            check(not output or int(output)<=p[3],f"{name} 最大输出不得超过 {p[3]}。")
        effort=row.get("effort") or "auto"
        levels=p[1] if p else (CLAUDE_LEVELS if protocol=="anthropic" else API_LEVELS)
        check(effort=="auto" or effort in levels,"该协议不支持选中的推理强度。")
        limits=row.get("effort_outputs",{})
        limit=int(output) if output else p[3] if p else window
        check(isinstance(limits,dict) and all(k in levels and type(v) is int and 0<v<=limit for k,v in limits.items()),
              "每档输出须为正整数且不得超过已声明的上限。")
        models.append(dict(id=name, tier=row["tier"], window=window, output=int(output) if output else None,
                           effort=effort,efforts=list(levels) if (p or effort!="auto" or limits) else [],
                           effort_outputs=limits,
                           cliff=number(row.get("cliff") or window, 1, window, "加价阈值", int),
                           price_in=number(row["price_in"], 0, 100000, "输入价格"),
                           price_out=number(row["price_out"], 0, 100000, "输出价格")))
    return models


def probe(protocol, base, key, model=None):
    native = protocol == "anthropic"
    headers = ({"x-api-key": key, "anthropic-version":"2023-06-01"} if native
               else {"Authorization":"Bearer " + key})
    url = base + ("/v1" if native else "")
    try:
        with httpx.Client(headers=headers, timeout=18, follow_redirects=False) as client:
            if model:
                from types import SimpleNamespace
                payload={"model":model["id"],"messages":[{"role":"user","content":"Reply OK."}]}
                from .capabilities import parameters,profile,ProviderParameterError
                p=profile(protocol,model["id"])
                level=model.get("effort","auto")
                if level=="auto":
                    level=p[2] if p else ""
                spec=SimpleNamespace(model=protocol+"/"+model["id"],provider=protocol,effort=level,
                    output=model.get("effort_outputs",{}).get(level) or model.get("output"))
                try:
                    payload.update(parameters(SimpleNamespace(spec=spec,base_url=base,api_key=key)))
                except ProviderParameterError as exc:
                    raise FileInputError(str(exc)) from None
                response = client.post(url + ("/messages" if native else "/chat/completions"),json=payload)
            else:
                response = client.get(url + "/models")
            status = response.status_code
            errors = {401:"鉴权失败，请检查密钥。",403:"服务拒绝访问，请核对权限。",
                      429:"请求受限，请检查频率或额度。",404:"未找到接口，请核对地址或手动添加模型。"}
            check(status == 200, errors.get(status, f"服务返回 HTTP {status}，请检查地址、协议和模型。"))
            data = response.json()
            check(isinstance(data, dict), "响应格式不兼容。")
            if model:
                check(data.get("content" if native else "choices"), "服务未返回有效的对话结果。")
                return {"tested":True}
            ids = [m["id"] for m in data.get("data",[]) if isinstance(m,dict)
                   and isinstance(m.get("id"),str) and key not in m["id"] and not CREDENTIAL.search(m["id"])]
            check(ids, "服务未提供模型列表，可以手动输入模型 ID。")
            return {"ids":sorted(set(ids))[:1000]}
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        if isinstance(exc, FileInputError):
            raise
        raise FileInputError("连接超时或响应格式不兼容，请检查基础地址和协议。") from None


class Preferences:
    def __init__(self, settings):
        self.lock = threading.RLock()
        self.permission_epoch = 0
        self.db = sqlite3.connect(settings.checkpoint_db_path.absolute().parent/"web-settings.sqlite",
                                  check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS connections(id TEXT PRIMARY KEY, info TEXT, secret BLOB);
            CREATE TABLE IF NOT EXISTS prefs(id INTEGER PRIMARY KEY, data TEXT);
        """)
        self.defaults = dict(active="", profile="experiment", send="enter", theme="light",
                             readonly=False, allow_real=True, escalate=True)
        with self.db:
            stored = self.db.execute("SELECT data FROM prefs WHERE id=1").fetchone()
            if stored:
                old = json.loads(stored[0])
                if "budget" in old:
                    old.pop("budget")
                    self.save_prefs(old)

    def prefs(self):
        with self.lock:
            row = self.db.execute("SELECT data FROM prefs WHERE id=1").fetchone()
            current={**self.defaults, **(json.loads(row[0]) if row else {})}
            if os.getenv("HYBRID_MOCK_ONLY")=="1":
                current.update(allow_real=False,active="")
            return current

    def save_prefs(self, data):
        self.db.execute("INSERT OR REPLACE INTO prefs VALUES(1,?)", (json.dumps(data),))

    def state(self):
        with self.lock:
            # Older connected MCP workers still read this field until their next launch.
            return dict(prefs={**self.prefs(),"budget":None}, connections=[json.loads(r[0]) for r in
                        self.db.execute("SELECT info FROM connections ORDER BY rowid")])

    def credentials(self, form):
        protocol, url = endpoint(form)
        ident = form.get("id","")
        binding = (protocol + ":" + url).encode()
        key = form.get("key","").strip()
        if ident:
            row = self.db.execute("SELECT * FROM connections WHERE id=?", (ident,)).fetchone()
            check(row, "连接不存在，请刷新。")
            old = json.loads(row["info"])
            check(old["revision"] == form.get("revision"), "连接已更新，请重新打开。")
            if not key:
                check((old["protocol"], old["url"]) == (protocol,url), "更换地址或协议后，请重新输入新密钥。")
                key = protect(row["secret"], binding, read=True)
        check(key and key.isascii() and key.isprintable() and not re.search(r"\s",key), "请输入有效密钥。")
        return protocol, url, key, binding

    def handle(self, form):
        op, ident = form["op"], form.get("id","")
        if os.getenv("HYBRID_MOCK_ONLY")=="1" and op not in ("save_prefs","preferences"):
            raise FileInputError("本地体验版不连接真实服务。请从完整环境启动。")
        if op in ("discover","probe"):
            with self.lock:
                protocol, url, key, _ = self.credentials(form)
            if op == "probe":
                check(self.prefs()["allow_real"], "请先在全局设置中允许真实调用。")
                return probe(protocol, url, key, models_for(form)[0])
            return probe(protocol, url, key)
        with self.lock, self.db:
            prefs = self.prefs()
            if op == "save_connection":
                protocol, url, key, binding = self.credentials(form)
                name = form.get("name","").strip()
                check(0 < len(name) <= 48 and name.isprintable() and not CREDENTIAL.search(name),
                      "请填写连接名称，最多 48 个字符。")
                ident = ident or uuid.uuid4().hex
                info = dict(id=ident, name=name, protocol=protocol, url=url,
                            revision=uuid.uuid4().hex, models=models_for(form))
                check(key not in json.dumps(info,ensure_ascii=False), "请勿将密钥填入其他字段。")
                self.db.execute("INSERT OR REPLACE INTO connections VALUES(?,?,?)",
                                (ident,json.dumps(info),protect(key,binding)))
                prefs["active"] = ident
            elif op in ("activate","remove_connection"):
                if ident:
                    check(self.db.execute("SELECT 1 FROM connections WHERE id=?", (ident,)).fetchone(),
                          "找不到该连接。")
                if op == "activate":
                    prefs["active"] = ident
                else:
                    self.db.execute("DELETE FROM connections WHERE id=?", (ident,))
                    if prefs["active"] == ident:
                        prefs["active"] = ""
            elif op == "save_prefs":
                for field, values in [("profile",("experiment","creative")),("theme",("light","dark")),
                                      ("send",("enter","ctrl"))]:
                    check(form[field] in values, "设置项无效。")
                    prefs[field] = form[field]
                for field in ("readonly","allow_real","escalate"):
                    check(form[field] in ("0","1"), "权限项无效。")
                    prefs[field] = form[field]=="1"
            if prefs['readonly']:
                self.permission_epoch += 1
            self.save_prefs(prefs)
        return self.state()

    def options(self, settings, mode, expected=None, execute=False):
        with self.lock:
            prefs = self.prefs()
            check(not (execute and mode=="hybrid" and not prefs["allow_real"]), "真实调用已在全局设置中关闭。")
            info, key = None, ""
            if prefs["active"]:
                row = self.db.execute("SELECT * FROM connections WHERE id=?", (prefs["active"],)).fetchone()
                check(row, "当前连接不存在，请重新选择。")
                info = json.loads(row["info"])
                if execute and mode=="hybrid":
                    key = protect(row["secret"], (info["protocol"]+":"+info["url"]).encode(), read=True)
            revision = info["revision"] if info else ""
            check(expected is None or revision == expected, "API 配置已变化，请刷新。旧任务修订需使用原连接。")
            return replace(settings, execution_mode=mode, web_provider=info, web_key=key,
                           max_step_retries=settings.max_step_retries if prefs["escalate"] else 0)
