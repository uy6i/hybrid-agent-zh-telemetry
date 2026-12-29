"""运行本地体验版。只安装 mock 依赖，永不切换到真实服务。"""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import venv

ROOT = Path(__file__).resolve().parent
FLOW = ROOT / "scripts" / "workflow"
VENV = ROOT / ".venv-mock"
PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def prepare(env):
    import tomllib

    if VENV.is_symlink() or getattr(VENV, "is_junction", lambda: False)():
        raise SystemExit("体验环境目录不能是链接。请在新解压的文件夹中启动。")
    if not PYTHON.is_file():
        if VENV.exists() and not (VENV / "pyvenv.cfg").is_file():
            raise SystemExit("已有同名目录 .venv-mock，请换到新解压的文件夹。")
        print("正在创建独立的 Python 环境…", flush=True)
        venv.create(VENV, with_pip=True)
    if not (VENV / "pyvenv.cfg").is_file():
        raise SystemExit("体验环境无效，请换到新解压的文件夹。")
    config = tomllib.loads((FLOW / "pyproject.toml").read_text(encoding="utf8"))
    # Keep the quick start small. The document/OCR extensions and live models use the full install.
    core = ("langgraph", "pydantic", "python-dotenv", "pyyaml", "httpx", "starlette",
            "uvicorn", "websockets", "python-multipart")
    deps = [item for item in config["project"]["dependencies"] if item.startswith(core)]
    marker = VENV / "mock-requirements.txt"
    if not marker.exists() or marker.read_text(encoding="utf8") != "\n".join(deps):
        print("正在下载本地体验所需的依赖，首次启动请保持联网…", flush=True)
        subprocess.run([str(PYTHON), "-I", "-m", "pip", "install",
                        "--disable-pip-version-check", *deps], env=env, check=True)
        marker.write_text("\n".join(deps), encoding="utf8")


def check(env, verbose=False):
    with tempfile.TemporaryDirectory() as tmp:
        isolated = dict(env, LANGGRAPH_CHECKPOINT_DB=str(Path(tmp) / "demo.sqlite"),
                        AUDIT_LOG_PATH=str(Path(tmp) / "demo.jsonl"))
        demo = subprocess.run([str(PYTHON), "run_demo.py"], cwd=FLOW, env=isolated,
                              stdout=subprocess.PIPE, encoding="utf8", check=True)
        if verbose:
            print(demo.stdout)
        if ("【等待人工审批】" not in demo.stdout or "【流程结束】已完成" not in demo.stdout
                or demo.stdout.count("【用量仪表盘】") != 2):
            raise SystemExit("自检未通过，请核对原版 models.yaml 和运行环境。")
    print("自检通过｜已模拟审批和完成，显示两次用量面板。未调用付费模型。")


def main():
    parser = argparse.ArgumentParser(description="中文工作流本地体验")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="安装依赖、自检并退出")
    mode.add_argument("--edit", action="store_true", help="自检后直接进入本地文件向导")
    mode.add_argument("--web", action="store_true", help="打开本机模拟工作台")
    args = parser.parse_args()
    if sys.version_info < (3, 11):
        raise SystemExit("请先安装 Python 3.11 或 3.12。")
    if not (FLOW / "run_demo.py").is_file():
        raise SystemExit("请下载并解压整个仓库，不要只下载启动文件。")
    env = dict(os.environ, EXECUTION_MODE="mock", PYTHON_DOTENV_DISABLED="1",
               PYTHONUTF8="1", PYTHONPATH=str(FLOW / "src"), PYTHONNOUSERSITE="1",
               MODELS_CONFIG_PATH=str(FLOW / "models.yaml"), REQUIRE_HUMAN_APPROVAL="true",
               LANGGRAPH_CHECKPOINT_DB=str(FLOW / "data/local.sqlite"),
               AUDIT_LOG_PATH=str(FLOW / "data/local.jsonl"))
    env["HYBRID_MOCK_ONLY"]="1"
    prepare(env)
    check(env)
    if args.check:
        return
    print("工作文件夹：", FLOW / "workspace")
    command = [str(PYTHON), "-m", "hybrid_agent.cli", "edit"]
    def web():
        print("模拟工作台 http://127.0.0.1:18765/   Ctrl+C 退出", flush=True)
        return subprocess.call([str(PYTHON), "-m", "hybrid_agent.web", "--port", "18765", "--open"],
                               cwd=FLOW, env=env)
    if args.web:
        sys.exit(web())
    if args.edit:
        sys.exit(subprocess.call(command, cwd=FLOW, env=env))
    while True:
        option = input("\n1 看模拟演示    2 打开文件修改与撤销向导    3 打开模拟工作台    回车退出\n请选择：").strip()
        if not option:
            return
        if option == "1":
            print("演示会故意让前两档失败，再自动切换到第三档，这是预期行为。")
            check(env, verbose=True)
        elif option == "3":
            sys.exit(web())
        elif option == "2":
            # 终端逐行交互；通过管道提供答案时，把父进程预读的后续输入也交给向导。
            if not sys.stdin.isatty():
                sys.exit(subprocess.run(command, cwd=FLOW, env=env, input=sys.stdin.read(),
                                        encoding="utf8").returncode)
            subprocess.run(command, cwd=FLOW, env=env)
        else:
            print("请输入 1 或 2。")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\n已退出。")
    except (OSError, subprocess.CalledProcessError):
        sys.exit("启动失败。请检查网络、目录写入权限和 Python 环境，参考 README 的常见问题。")
