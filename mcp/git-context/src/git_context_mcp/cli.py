from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from .errors import AgentContextError
from .paths import CORE_ENV, WORKSPACE_ENV, default_project_root


def main(argv: list[str] | None = None) -> int:
    _configure_utf8_stdio()

    parser = argparse.ArgumentParser(prog="git-context")
    subparsers = parser.add_subparsers(dest="command", required=True)

    check_parser = subparsers.add_parser(
        "check-cards",
        help="Проверить карточки досок workspace по каталогам core. Код возврата 1 — есть ошибки.",
    )
    check_parser.add_argument("--all", action="store_true", help="все карточки, а не только изменённые")
    check_parser.add_argument("--workspace", help="репозиторий с досками; по умолчанию — сам ArtelFlow")
    check_parser.add_argument("--core", help="папка флоу; по умолчанию — core/ этого ArtelFlow")

    knowledge_parser = subparsers.add_parser(
        "check-knowledge",
        help="Проверить знания workspace: ссылки, ресурсы, части. Код возврата 1 — есть ошибки.",
    )
    knowledge_parser.add_argument("--workspace", help="workspace; по умолчанию — сам ArtelFlow")

    args = parser.parse_args(argv)
    if args.command == "check-knowledge":
        return _check_knowledge(args, default_project_root())
    return _check_cards(args, default_project_root())


def _check_knowledge(args: argparse.Namespace, project_root: Path) -> int:
    from .knowledge_check import check_knowledge
    from .paths import workspace_path

    if args.workspace:
        os.environ[WORKSPACE_ENV] = str(Path(args.workspace).resolve())
    report = check_knowledge(workspace_path(project_root))
    for line in report.warnings:
        print(f"предупреждение: {line}")
    for line in report.errors:
        print(line)
    print(f"проверено файлов знаний: {report.checked}, ошибок: {len(report.errors)}")
    return 1 if report.errors else 0


def _check_cards(args: argparse.Namespace, project_root: Path) -> int:
    from .git_tasks.check import check_cards

    if args.workspace:
        os.environ[WORKSPACE_ENV] = str(Path(args.workspace).resolve())
    if args.core:
        os.environ[CORE_ENV] = str(Path(args.core).resolve())
    try:
        report = check_cards(project_root, only_changed=not args.all)
    except AgentContextError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if report.checked == 0:
        print("изменённых карточек нет" if not args.all else "карточек нет")
        return 0
    for line in report.errors:
        print(line)
    print(f"проверено карточек: {report.checked}, ошибок: {len(report.errors)}")
    return 1 if report.errors else 0


def _configure_utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
