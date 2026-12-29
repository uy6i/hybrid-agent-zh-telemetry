"""Durable workspace records and explicit, recoverable local schedules."""
import asyncio
import json
import math
import sqlite3
import time
import uuid
from starlette.datastructures import FormData
from .file_input import FileInputError, CREDENTIAL
from .workbench import check
from .flows import clean,packed
from .router import HybridRouter

OPS={"journal","journal_write","schedule_create","schedule_list","schedule_control","inbox"}
KINDS={"canvas","plan","memory","instructions","templates"}


def validate(key, value):
    if key=="canvas":
        check(isinstance(value,dict) and isinstance(value.get("name"),str) and
              isinstance(value.get("text"),str) and isinstance(value.get("versions"),list))
    elif key=="instructions":
        check(isinstance(value,str))
    else:
        check(isinstance(value,list) and all(isinstance(x,dict) and isinstance(x.get("text"),str) for x in value))
    check(not CREDENTIAL.search(packed(value)),"疑似包含凭据，已阻止保存。")


class Journal:
    def __init__(self,desk):
        self.d=desk
        self.db=desk.db
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS hf_notes(
           kind TEXT PRIMARY KEY, version INTEGER, value TEXT, updated REAL);
        CREATE TABLE IF NOT EXISTS hf_schedules(
           id TEXT PRIMARY KEY, data TEXT, due REAL, state TEXT, room TEXT, reason TEXT);
        CREATE TABLE IF NOT EXISTS hf_inbox(
           seq INTEGER PRIMARY KEY AUTOINCREMENT, room TEXT NOT NULL, stamp REAL NOT NULL);
        UPDATE hf_schedules SET state='blocked',reason='上次提交结果未知，请核对任务后再恢复。'
          WHERE state='dispatching';
        """)

    def announce(self, project, room, external, event="start"):
        """Publish accepted work from either adapter while the project lock is held."""
        if external:
            with self.db:
                self.db.execute("INSERT INTO hf_inbox(room,stamp) VALUES(?,?)",(room,time.time()))
        if self.d.notify:
            self.d.notify(event, project, room, external)

    def inbox(self, after):
        # Each signal is saved under the same lock as the last turn in the room.
        # Resolve it as of that stamp, even if the user has since sent a web reply.
        query = """
            SELECT i.seq, i.room, i.stamp, t.tid
            FROM hf_inbox AS i
            LEFT JOIN web_rooms AS r ON r.room=i.room
            JOIN web_turns AS t ON t.rowid=(
                SELECT rowid FROM web_turns
                WHERE room=i.room AND created<=i.stamp
                ORDER BY created DESC, rowid DESC LIMIT 1)
            WHERE COALESCE(r.archived,0)=0
        """
        items = [dict(row) for row in self.db.execute(
            query + " AND i.seq>? ORDER BY i.seq", (after,))]
        latest = items[-1] if items else self.db.execute(query + " ORDER BY i.seq DESC LIMIT 1").fetchone()
        return {"items": items, "latest": dict(latest) if latest else None}

    def all(self):
        return {k:dict(value=json.loads(v),version=n,updated=t) for k,n,v,t in
                self.db.execute("SELECT kind,version,value,updated FROM hf_notes")}

    def handle(self,form):
        op=form["op"]
        if op=="journal":
            return {"items":self.all()}
        if op=="journal_write":
            key=form["kind"]
            check(key in KINDS)
            value=json.loads(form["value"])
            validate(key,value)
            current=self.db.execute("SELECT version,value FROM hf_notes WHERE kind=?",(key,)).fetchone()
            version=current[0] if current else 0
            if current and current[1]==packed(value):
                return dict(version=version)
            check(version==int(form["version"]),"另一窗口已保存新版本。当前副本已保留，请先解决冲突。")
            with self.db:
                self.db.execute("INSERT OR REPLACE INTO hf_notes VALUES(?,?,?,?)",
                                (key,version+1,packed(value),time.time()))
            return dict(version=version+1)
        if op=="inbox":
            return self.inbox(max(0,int(form.get("after",0))))
        if op=="schedule_list":
            return {"items":[dict(id=i,due=t,state=s,room=r,reason=why,**json.loads(d))
                for i,d,t,s,r,why in self.db.execute("SELECT * FROM hf_schedules ORDER BY due")]}
        check(form.get("source")=="web","请在工作台管理定时任务。")
        if op=="schedule_create":
            mode=form.get("mode","mock")
            check(mode in {"mock","hybrid"})
            check(mode=="mock" or form.get("confirm_cost")=="确认真实调用","请确认定时任务的真实调用。")
            model=form["model"]
            revision=form.get("revision","")
            router=HybridRouter(self.d.preferences.options(self.d.settings,mode,revision,True))
            check(model and router.is_available(model)[0],"请选择可用的执行模型。")
            due=float(form["due"])
            check(math.isfinite(due) and due>time.time(),"请选择将来的执行时间。")
            interval=int(form.get("interval",0))
            check(interval in (0,3600,86400,604800))
            rounds=int(form.get("rounds",1))
            check(rounds>=1 and (interval or rounds==1),"请核对研究轮次和时间间隔。")
            data=dict(mode=mode,model=model,text=clean(form["text"]),revision=revision,interval=interval,
                      remaining=rounds,completed=0,chain=form.get("chain")=="1",
                      project=form.get("project","default"),collaboration=form.get("collaboration")=="1",auto_plan=form.get("auto_plan")=="1")
            i=uuid.uuid4().hex
            with self.db:
                self.db.execute("INSERT INTO hf_schedules VALUES(?,?,?,'ready','','')",(i,packed(data),due))
            return {"id":i}
        action=form["action"]
        row=self.db.execute("SELECT * FROM hf_schedules WHERE id=?",(form["id"],)).fetchone()
        check(row and row["state"] not in ("done","cancelled","dispatching"))
        check(action in ("resume","pause","cancel"))
        if action=="resume" and json.loads(row["data"])["mode"]=="hybrid":
            check(form.get("confirm_cost")=="确认真实调用","恢复可能再次发起真实请求，请先确认。")
        with self.db:
            self.db.execute("UPDATE hf_schedules SET state=?,reason='' WHERE id=?",
                 ({"resume":"ready","pause":"paused","cancel":"cancelled"}[action],form["id"]))
        return {}

    def tick(self):
        with self.d.lock:
            rows=self.db.execute("SELECT * FROM hf_schedules WHERE state='ready' AND due<=?",(time.time(),)).fetchall()
            for row in rows:
                data=json.loads(row["data"])
                project=data["project"]
                i=row["id"]
                with self.db:
                    updated=self.db.execute("UPDATE hf_schedules SET state='dispatching' WHERE id=? AND state='ready'",(i,)).rowcount
                if not updated:
                    continue
                try:
                    task=data["text"]
                    if data["chain"] and row["room"]:
                        last=self.d.detail(row["room"])[-1]
                        if last["status"]!="done":
                            raise FileInputError("上一轮未通过验收，请核对后恢复。")
                        task+="\n请基于上一轮已确认的成果继续研究，补充新证据并避免重复。\n上轮资料：\n"+last["reply"]
                    values=dict(op="send",source="schedule",text=task,revision=data["revision"],profile="experiment",
                          confirm_chain="1" if data["chain"] and data["remaining"]>1 else "0",
                          project=project,mode=data["mode"],model=data["model"],history_mode="off",
                          collaboration="1" if data["collaboration"] else "0",auto_plan="1" if data.get("auto_plan") else "0",confirm_cost="确认真实调用")
                    job=self.d.send(FormData(values))
                    data["completed"]+=1
                    data["remaining"]-=1
                    state="ready" if data["remaining"] else "done"
                    with self.db:
                        self.db.execute("UPDATE hf_schedules SET data=?,room=?,due=?,state=?,reason='' WHERE id=?",
                            (packed(data),job["room"],time.time()+data["interval"],state,i))
                except Exception as exc:
                    message=str(exc) if isinstance(exc,FileInputError) else "无法确认提交结果，请检查对话。"
                    with self.db:
                        self.db.execute("UPDATE hf_schedules SET state='blocked',reason=? WHERE id=?",(message,i))
                    if self.d.notify:
                        self.d.notify("schedule",project,"")


def tick_all(projects):
    with projects.lock:
        ids=[x["id"] for x in projects.catalog() if not x["hidden"]]
    for pid in ids:
        if pid not in projects.desks:
            db=projects.home/pid/"checkpoints.sqlite"
            if not db.is_file():
                continue
            try:
                from contextlib import closing
                with closing(sqlite3.connect(db.as_uri()+"?mode=ro",uri=True)) as probe:
                    if not probe.execute("SELECT 1 FROM hf_schedules WHERE state IN ('ready','dispatching') LIMIT 1").fetchone():
                        continue
            except sqlite3.Error:
                continue
            projects.handle(FormData({"project":pid,"op":"schedule_list"}))
        projects.desks[pid].journal.tick()


async def schedule_loop(projects):
    while True:
        await asyncio.sleep(4)
        try:
            await asyncio.to_thread(tick_all,projects)
        except (OSError,sqlite3.Error,ValueError):
            await asyncio.sleep(4)
