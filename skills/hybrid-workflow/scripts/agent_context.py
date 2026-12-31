"""Read an existing Hybrid turn through the installed local adapter, without replay."""
import argparse
import json
import re
import sys
from pathlib import Path


def snapshot(read_turn, project, room, turn):
    data = read_turn(project=project, room=room, turn=turn, size=1, wait_seconds=0)
    fields = ("id", "turn", "count", "version", "status", "mode", "model", "context_percent",
              "context_usage", "agent_contexts", "continued_from", "continuation_room")
    return dict(project=project, room=room, **{k: data[k] for k in fields if k in data})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument("--room", required=True)
    parser.add_argument("--turn", type=int, default=-1)
    args = parser.parse_args()
    if not re.fullmatch(r"default|[0-9a-f]{32}", args.project) or not re.fullmatch(r"[\w.-]{1,255}", args.room):
        parser.error("请使用工作台返回的项目和对话号。")
    adapter = Path(__file__).resolve().parents[3] / "scripts" / "workflow" / "hybrid_mcp"
    if not (adapter / "server.py").is_file():
        raise SystemExit("请使用完整 Hybrid 仓库中随附的查询脚本，确保已安装工作台依赖。")
    sys.path.insert(0, str(adapter))
    from server import read_turn, ToolError
    try:
        print(json.dumps(snapshot(read_turn, **vars(args)), ensure_ascii=False))
    except ToolError:
        raise SystemExit("未读到本轮，请核对工作台连接和任务位置，无需重新派单。") from None


if __name__ == "__main__":
    main()
