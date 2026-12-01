"""MCP-сервер Яндекс Трекера для ArtelFlow. Устанавливается по желанию.

Задачи в трекере читаются и пишутся напрямую, без синхронизации с git-досками.
Справочники components/tags берутся из core/ ArtelFlow, как у git-context.
Токены — в .env этой папки или в переменных окружения YANDEX_TRACKER_*.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

from git_context_mcp.catalog_values import find_unknown, load_allowed_values_from_layout
from git_context_mcp.errors import ConfigurationError
from git_context_mcp.paths import default_project_root

from .client import tracker_client_from_env
from .context_builder import build_context

PACKAGE_ROOT = Path(__file__).resolve().parents[2]

mcp = FastMCP(
    "yandex-tracker",
    instructions=(
        "Work with tasks that live in Yandex Tracker: read, create, update, comment, link, transition. "
        "Tasks on git boards are handled by the git-context server; the two are not synchronized."
    ),
)


def _flow_root() -> Path:
    """Корень git-context: от него берутся core/ (схема, роли) и workspace (данные проекта)."""
    return default_project_root()


@mcp.tool(
    name="tracker.build_context",
    description=(
        "Yandex Tracker. Build a context package for an existing Yandex Tracker task: task fields, "
        "comments, small agent-native text attachments, and AI_CONTEXT git files if present. "
        "Use only to read old Tracker tasks or during migration. Does not update Tracker."
    ),
)
def tracker_build_context(task_id: str) -> dict[str, Any]:
    return build_context(task_id, project_root=_flow_root())


@mcp.tool(
    name="tracker.create_task",
    description=(
        "Yandex Tracker. Create a Yandex Tracker task from a payload. Hard-rejects components/tags "
        "outside domains/project/values.yaml of the workspace."
    ),
)
def tracker_create_task(payload: dict[str, Any]) -> dict[str, Any]:
    project_root = PACKAGE_ROOT
    allowed = load_allowed_values_from_layout(_flow_root())
    _reject_unknown_task_values(payload, allowed)
    client = tracker_client_from_env(project_root)
    return client.create_task(payload)


@mcp.tool(
    name="tracker.update_task",
    description=(
        "Yandex Tracker. Patch an existing Yandex Tracker task with an explicit Tracker API patch. "
        "Transitional only."
    ),
)
def tracker_update_task(task_id: str, patch: dict[str, Any]) -> dict[str, Any]:
    client = tracker_client_from_env(PACKAGE_ROOT)
    return client.update_task(task_id=task_id, patch=patch)


@mcp.tool(
    name="tracker.add_comment",
    description=(
        "Yandex Tracker. Add a comment to an existing Yandex Tracker task."
    ),
)
def tracker_add_comment(task_id: str, text: str) -> dict[str, Any]:
    client = tracker_client_from_env(PACKAGE_ROOT)
    return client.add_comment(task_id=task_id, text=text)


@mcp.tool(
    name="tracker.get_linked_tasks",
    description=(
        "Yandex Tracker. Get explicit issue links for one Yandex Tracker task. Read-only."
    ),
)
def tracker_get_linked_tasks(task_id: str) -> dict[str, Any]:
    client = tracker_client_from_env(PACKAGE_ROOT)
    return client.get_linked_tasks(task_id=task_id)


@mcp.tool(
    name="tracker.get_components",
    description=(
        "Yandex Tracker. Get the component catalog for one Yandex Tracker queue. Read-only."
    ),
)
def tracker_get_components(queue: str) -> dict[str, Any]:
    client = tracker_client_from_env(PACKAGE_ROOT)
    return client.get_components(queue=queue)


@mcp.tool(
    name="tracker.link_tasks",
    description=(
        "Yandex Tracker. Create an explicit link between two Yandex Tracker tasks."
    ),
)
def tracker_link_tasks(source_task_id: str, target_task_id: str, relation: str) -> dict[str, Any]:
    client = tracker_client_from_env(PACKAGE_ROOT)
    return client.link_tasks(
        source_task_id=source_task_id,
        target_task_id=target_task_id,
        relation=relation,
    )


@mcp.tool(
    name="tracker.get_transitions",
    description=(
        "Yandex Tracker. Get status transitions available for one Yandex Tracker task. Read-only."
    ),
)
def tracker_get_transitions(task_id: str) -> dict[str, Any]:
    client = tracker_client_from_env(PACKAGE_ROOT)
    return client.get_transitions(task_id=task_id)


@mcp.tool(
    name="tracker.transition_task",
    description=(
        "Yandex Tracker. Execute a Yandex Tracker status transition for one task. Git task statuses change through task.set_status."
    ),
)
def tracker_transition_task(
    task_id: str,
    transition: str,
    values: dict[str, Any] | None = None,
    comment: str | None = None,
) -> dict[str, Any]:
    client = tracker_client_from_env(PACKAGE_ROOT)
    return client.transition_task(
        task_id=task_id,
        transition=transition,
        values=values,
        comment=comment,
    )


def _reject_unknown_task_values(payload: dict[str, Any], allowed: dict[str, list[str]]) -> None:
    errors: list[str] = []
    for field_name in ("components", "tags"):
        raw = payload.get(field_name)
        if not isinstance(raw, list):
            continue
        values = [item for item in raw if isinstance(item, str)]
        unknown = find_unknown(values, allowed.get(field_name, []))
        if unknown:
            errors.append(f"{field_name} вне values.yaml: {', '.join(unknown)}")

    if errors:
        raise ConfigurationError(
            "tracker.create_task отклонён — "
            + "; ".join(errors)
            + ". Добавь значение в domains/project/values.yaml workspace отдельным коммитом пользователя."
        )


def main(argv: list[str] | None = None) -> int:
    import argparse
    import os

    from git_context_mcp.paths import CORE_ENV, WORKSPACE_ENV

    parser = argparse.ArgumentParser(prog="yandex-tracker-server")
    parser.add_argument("--workspace", help="Репозиторий знаний для AI_CONTEXT задач трекера.")
    parser.add_argument("--core", help="Папка флоу ArtelFlow (справочники components/tags).")
    args = parser.parse_args(argv)
    if args.workspace:
        os.environ[WORKSPACE_ENV] = str(Path(args.workspace).resolve())
    if args.core:
        os.environ[CORE_ENV] = str(Path(args.core).resolve())
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    mcp.run("stdio")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
