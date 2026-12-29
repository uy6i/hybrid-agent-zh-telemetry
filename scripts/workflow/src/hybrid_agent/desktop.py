"""Windows desktop entry point. Shares the loopback workbench without taking ownership of an existing service."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time

import httpx

ORIGIN="http://127.0.0.1:8765"
HOME=Path(__file__).resolve().parents[2]
CLASS="Hybrid.LocalWorkbench.Tray"
HOTKEY=0xaced


def browser():
    for directory, suffix in (("ProgramFiles(x86)","Microsoft/Edge/Application/msedge.exe"),
                              ("ProgramFiles","Microsoft/Edge/Application/msedge.exe"),
                              ("ProgramFiles","Google/Chrome/Application/chrome.exe"),
                              ("LOCALAPPDATA","Google/Chrome/Application/chrome.exe")):
        if os.environ.get(directory):
            path=Path(os.environ[directory])/suffix
            if path.is_file():
                return str(path)
    raise RuntimeError("请先安装 Edge 或 Chrome。")


def session():
    with httpx.Client(trust_env=False,timeout=2) as c:
        try:
            page=c.get(ORIGIN+"/")
        except httpx.ConnectError:
            return None
        marker=re.search(r'<meta name="session" content="([a-f0-9]{48})">',page.text)
        if not marker or "Hybrid · 对话工作台" not in page.text:
            raise RuntimeError("8765 并非 Hybrid 服务。")
        return marker[1]


def ensure_server():
    if session():
        return None
    exe=HOME/".venv/Scripts/python.exe"
    worker=subprocess.Popen([str(exe),"-B","-m","hybrid_agent.web"],cwd=HOME,
        env={**os.environ,"PYTHONPATH":str(HOME/"src"),"PYTHONUTF8":"1"},shell=False,
        creationflags=subprocess.CREATE_NO_WINDOW,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    for _ in range(50):
        if session():
            return worker
        if worker.poll() is not None:
            break
        time.sleep(.3)
    raise RuntimeError("工作台未启动，请检查端口或从启动聊天.cmd 查看错误信息。")


def app_args():
    profile=Path(os.environ["LOCALAPPDATA"])/"Hybrid"/"DesktopProfile"
    return [browser(),"--app="+ORIGIN+"/","--user-data-dir="+str(profile),"--no-first-run","--no-default-browser-check"]


def main():
    import win32api
    import win32con as c
    import win32gui as g
    parser=argparse.ArgumentParser()
    parser.add_argument("--check",action="store_true")
    if parser.parse_args().check:
        assert Path(app_args()[0]).exists() and hasattr(g,"Shell_NotifyIcon")
        print("Desktop runtime, native tray bindings and browser found.")
        return
    event=c.WM_APP+1
    signal=c.WM_APP+2
    existing=g.FindWindow(CLASS,None)
    if existing:
        g.PostMessage(existing,c.WM_COMMAND,1,0)
        return
    ensure_server()
    quit_event=threading.Event()
    child=None
    def show():
        nonlocal child
        import win32process
        handles=[]
        def find(h,_):
            if g.IsWindowVisible(h) and g.GetClassName(h)=="Chrome_WidgetWin_1" and child:
                if win32process.GetWindowThreadProcessId(h)[1]==child.pid:
                    handles.append(h)
            return True
        if child and child.poll() is None:
            g.EnumWindows(find,None)
        if handles:
            g.ShowWindow(handles[0],c.SW_RESTORE)
            try:g.SetForegroundWindow(handles[0])
            except g.error: pass
        else:
            child=subprocess.Popen(app_args(),shell=False)
    def proc(hwnd,msg,w,l):
        if msg==event and l==c.WM_LBUTTONDBLCLK or msg==c.WM_HOTKEY or msg==c.WM_COMMAND and w==1:
            show()
        elif msg==event and l==c.WM_RBUTTONUP:
            menu=g.CreatePopupMenu()
            g.AppendMenu(menu,c.MF_STRING,1,"打开 Hybrid")
            g.AppendMenu(menu,c.MF_STRING,2,"退出托盘（保留服务）")
            g.SetForegroundWindow(hwnd)
            x,y=g.GetCursorPos()
            try:g.TrackPopupMenu(menu,c.TPM_LEFTALIGN|c.TPM_RIGHTBUTTON,x,y,0,hwnd,None)
            finally:g.DestroyMenu(menu)
        elif msg==signal:
            g.Shell_NotifyIcon(g.NIM_MODIFY,(hwnd,0,g.NIF_INFO,0,0,"","任务状态已更新，请查看任务中心。",6000,"Hybrid 工作台",g.NIIF_INFO))
        elif msg==c.WM_COMMAND and w==2 or msg==c.WM_CLOSE:
            g.DestroyWindow(hwnd)
        elif msg==c.WM_DESTROY:
            quit_event.set()
            if hotkey:
                g.UnregisterHotKey(hwnd,HOTKEY)
            g.Shell_NotifyIcon(g.NIM_DELETE,(hwnd,0))
            g.PostQuitMessage(0)
        else:
            return g.DefWindowProc(hwnd,msg,w,l)
        return 0
    wc=g.WNDCLASS()
    wc.lpfnWndProc=proc
    wc.lpszClassName=CLASS
    wc.hInstance=win32api.GetModuleHandle(None)
    g.RegisterClass(wc)
    hotkey=False
    hwnd=g.CreateWindow(CLASS,"Hybrid",0,0,0,0,0,0,0,wc.hInstance,None)
    try:
        g.RegisterHotKey(hwnd,HOTKEY,c.MOD_CONTROL|c.MOD_ALT,ord("H"))
        hotkey=True
    except g.error:
        pass
    icon=g.LoadIcon(0,c.IDI_APPLICATION)
    g.Shell_NotifyIcon(g.NIM_ADD,(hwnd,0,g.NIF_ICON|g.NIF_MESSAGE|g.NIF_TIP,event,icon,
                            "Hybrid · Ctrl+Alt+H" if hotkey else "Hybrid · 快捷键已占用"))
    def monitor():
        from websockets.sync.client import connect
        while not quit_event.is_set():
            try:
                token=session()
                if token:
                    with connect("ws://127.0.0.1:8765/ws",origin=ORIGIN,proxy=None,open_timeout=5) as ws:
                        ws.send(token)
                        for payload in ws:
                            if quit_event.is_set():
                                break
                            if json.loads(payload).get("event") in {"finish","flow_done","schedule"}:
                                g.PostMessage(hwnd,signal,0,0)
            except Exception:
                pass
            quit_event.wait(4)
    threading.Thread(target=monitor,daemon=True).start()
    show()
    g.PumpMessages()


if __name__=="__main__":
    try:
        main()
    except Exception as e:
        if "--check" in sys.argv:
            raise
        import ctypes
        ctypes.windll.user32.MessageBoxW(0,str(e),"Hybrid",0x10)
