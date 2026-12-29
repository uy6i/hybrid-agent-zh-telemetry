"""Process-local notifications. The normal HTTP API remains the source of truth."""
import asyncio
import secrets
from contextlib import suppress

from starlette.websockets import WebSocket, WebSocketDisconnect


class LiveUpdates:
    def __init__(self, host, token):
        self.host = host
        self.token = token
        self.loop = None
        self.clients = set()
        self.latest = None

    def notify(self, event, project, room="", external=False):
        # Called from the API worker or a background graph thread.
        if self.loop and not self.loop.is_closed():
            with suppress(RuntimeError):
                self.loop.call_soon_threadsafe(self.publish, event, project, room, external)

    def publish(self, event, project, room="", external=False):
        item = {"event": event, "project": project, "room": room}
        if external:
            item["follow"] = secrets.token_hex(10)
            self.latest = item
        for queue in self.clients:
            if queue.full():
                # Slow clients can resync from HTTP without retaining an unbounded backlog.
                while not queue.empty():
                    queue.get_nowait()
                queue.put_nowait({"event": "sync", "latest": self.latest})
            else:
                queue.put_nowait(item)

    async def connect(self, ws: WebSocket):
        if (ws.headers.get("host") != self.host or
                ws.headers.get("origin") != "http://" + self.host):
            await ws.close(code=1008)
            return
        await ws.accept()
        try:
            hello = await asyncio.wait_for(ws.receive(), timeout=5)
            if hello["type"] == "websocket.disconnect":
                return
            supplied = hello.get("text", "").encode()
            if not secrets.compare_digest(supplied, self.token.encode()):
                await ws.close(code=4403)
                return
        except asyncio.TimeoutError:
            await ws.close(code=1008)
            return

        queue = asyncio.Queue(maxsize=32)
        self.clients.add(queue)
        reader = asyncio.create_task(ws.receive())
        try:
            await ws.send_json({"event": "ready", "latest": self.latest})
            while True:
                pending = asyncio.create_task(queue.get())
                try:
                    done, _ = await asyncio.wait([reader, pending], return_when=asyncio.FIRST_COMPLETED)
                    if reader in done:
                        if reader.result()["type"] != "websocket.disconnect":
                            await ws.close(code=1008)
                        return
                    await asyncio.wait_for(ws.send_json(pending.result()), timeout=8)
                finally:
                    pending.cancel()
        except (WebSocketDisconnect, OSError, asyncio.TimeoutError):
            pass
        finally:
            self.clients.discard(queue)
            reader.cancel()
