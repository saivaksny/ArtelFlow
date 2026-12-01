from __future__ import annotations

import argparse
import json
import sys

from git_context_mcp.errors import AgentContextError
from git_context_mcp.paths import default_project_root
from git_context_mcp.yaml_support import dump_yaml

from .client import YandexTrackerClient
from .config import tracker_config_from_env
from .context_builder import build_context
from .server import PACKAGE_ROOT


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(prog="yandex-tracker")
    subparsers = parser.add_subparsers(dest="command", required=True)

    build_parser = subparsers.add_parser("build-context", help="Собрать контекст задачи трекера.")
    build_parser.add_argument("task_id", help="Ключ задачи трекера, например STARTUP-TEST-001.")
    build_parser.add_argument("--format", choices=["yaml", "json"], default="yaml")

    myself_parser = subparsers.add_parser("tracker-myself", help="Проверить токен Яндекс Трекера.")
    myself_parser.add_argument("--format", choices=["yaml", "json"], default="yaml")

    args = parser.parse_args(argv)
    try:
        if args.command == "build-context":
            result = build_context(args.task_id, project_root=default_project_root())
        else:
            config = tracker_config_from_env(PACKAGE_ROOT)
            result = YandexTrackerClient(
                token=config.token,
                cloud_org_id=config.cloud_org_id,
                base_url=config.base_url,
            ).myself()
    except AgentContextError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.format == "json":
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(dump_yaml(result), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
