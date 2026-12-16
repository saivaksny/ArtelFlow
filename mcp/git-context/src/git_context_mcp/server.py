from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

from .catalog_values import (
    load_allowed_values_from_layout,
    load_default_board_from_layout,
    load_role_contracts_from_layout,
)
from .errors import GitTaskError
from .git_tasks import GitTaskStore, normalize_key
from .git_tasks.assembly import build_task_context
from .git_tasks.inspect import inspect_task
from .git_tasks.preview import build_task_preview
from .models import load_models_from_layout, model_tier_names
from .paths import default_project_root
from .project_map import load_resources, resource_actions
from .team_roster import assignable_ids, load_team_roster_from_layout


mcp = FastMCP(
    "git-context",
    instructions=(
        "Manage git-native tasks stored as files under <workspace>/boards/<BOARD>/tasks and "
        "assemble working context from them. Use task.* to create/read/update tasks and context.build "
        "to assemble the working context of a task. Roles and the task schema come from the ArtelFlow core/; "
        "team, components and tags of the project come from workspace domains/project/. "
        "For existing tasks, the board "
        "is inferred from the task key when omitted. For task.prepare/create, the configured default board "
        "is used when omitted. Do not scan the knowledge repo."
    ),
)


_BOARD_RE = re.compile(r"^[A-Za-z][A-Za-z0-9]*$")


def _board_from_key(key: str) -> str:
    return normalize_key(key).split("-", 1)[0]


def _normalize_board(board: str) -> str:
    normalized = board.strip()
    if not _BOARD_RE.fullmatch(normalized):
        raise GitTaskError(f"Unsafe board name: {board!r}.")
    return normalized


def _resolve_board(project_root: Path, board: str | None, *keys: str) -> str:
    key_boards = {_board_from_key(key) for key in keys}
    if len(key_boards) > 1:
        raise GitTaskError("Cross-board task operation is not supported.")

    key_board = next(iter(key_boards), None)
    if board is None:
        return key_board or _normalize_board(load_default_board_from_layout(project_root))

    explicit_board = _normalize_board(board)
    if key_board is not None and explicit_board.casefold() != key_board.casefold():
        raise GitTaskError(
            f"Task key belongs to board {key_board}, but board={explicit_board!r} was provided."
        )
    return key_board or explicit_board


def _task_store(project_root: Path, board: str | None, *keys: str) -> GitTaskStore:
    resolved_board = _resolve_board(project_root, board, *keys)
    return GitTaskStore.from_default_layout(project_root, board=resolved_board)


# --- Git-native task tools (primary) ------------------------------------------
# Operate on the git task store under workspace/boards/<BOARD>. The board
# (boards/<BOARD>/_meta.yaml) must exist.


@mcp.tool(
    name="task.prepare",
    description=(
        "Validate an LLM-prepared git task draft and return a human-readable preview before creating it. "
        "Does not write, does not generate task meaning, does not assign the key (a numeric key is assigned at create). "
        "Requires one known role with a configured contract. Checks status/transition rules, "
        "sprint against boards/<BOARD>/_meta.yaml, and components/tags against "
        "domains/project/values.yaml of the workspace. Returns living_context with current_sprint, "
        "valid priorities/components/tags, valid_resources (resource -> action -> decision), and available assignees from domains/project/team.md. "
        "Also returns knowledge_gate: the reusable-knowledge flow from core/workflows/writing-for-agents.md, "
        "context_files existence/status, and warnings for local paths or missing knowledge files. "
        "Always returns requires_confirmation=true on success. "
        "Use before task.create so the user can review the task. "
        "When board is omitted, uses the only board of the workspace or the one with default: true in _meta.yaml."
    ),
)
def task_prepare(draft: dict[str, Any], board: str | None = None) -> dict[str, Any]:
    project_root = default_project_root()
    store = _task_store(project_root, board)
    allowed = load_allowed_values_from_layout(project_root)
    role_contracts = load_role_contracts_from_layout(project_root)
    team_roster = load_team_roster_from_layout(project_root)
    return build_task_preview(
        draft,
        allowed,
        role_contracts,
        store.meta(),
        team_roster=team_roster,
        knowledge_root=store.knowledge_root,
        resource_actions=_resource_actions(store),
        model_tiers=_model_tiers(project_root),
    )


@mcp.tool(
    name="task.create",
    description=(
        "Create a git task file boards/<BOARD>/tasks/<KEY>.md from a reviewed draft. "
        "Use only after task.prepare returned a preview and the user confirmed. "
        "Generates a numeric key <BOARD>-N from board meta; if the number is occupied, uses the next free N+1. "
        "draft.parent (a top-level key of the same board) makes the task a step: key <parent>.M with the next free M, "
        "a link «relates — шаг родителя (read: required)» to the parent is added, the board counter is untouched; "
        "a parent that is itself a step is rejected (two levels only). "
        "Defaults priority to normal and sprint to current_sprint when the draft has no sprint key "
        "(backlog only with explicit sprint: null); hard-rejects an unknown priority, missing/unknown role, a model outside the tiers of core/catalogs/models.json (optional field), "
        "unknown components/tags, unknown sprint, and assignee/observers outside team roster ids, "
        "hard-rejects resources that are not «<resource>: <action>» of domains/project/resources, "
        "and hard-rejects context_files that are missing or outside reusable knowledge dirs. "
        "and writes frontmatter plus body sections. Does not commit/push and does not link tasks. "
        "When board is omitted, uses the only board of the workspace or the one with default: true in _meta.yaml."
    ),
)
def task_create(draft: dict[str, Any], board: str | None = None) -> dict[str, Any]:
    project_root = default_project_root()
    store = _task_store(project_root, board)
    allowed = load_allowed_values_from_layout(project_root)
    role_contracts = load_role_contracts_from_layout(project_root)
    people = assignable_ids(load_team_roster_from_layout(project_root))
    return _git_task_result(
        store.create(
            draft,
            allowed=allowed,
            role_contracts=role_contracts,
            people=people,
            resource_actions=_resource_actions(store),
            model_tiers=_model_tiers(project_root),
        ),
        store,
    )


@mcp.tool(
    name="task.get",
    description=(
        "Read one git task file by key and return its frontmatter fields and body sections. "
        "Raw single-task read; for assembled working context (context_files content, linked-task summaries) "
        "use context.build. When board is omitted, infers it from the task key."
    ),
)
def task_get(key: str, board: str | None = None) -> dict[str, Any]:
    project_root = default_project_root()
    store = _task_store(project_root, board, key)
    return _git_task_result(store.read(key), store)


@mcp.tool(
    name="task.inspect",
    description=(
        "Read one git task as a compact triage card for lightweight assessment of linked tasks. "
        "Returns only frontmatter metadata and extracted previews of fixed sections: "
        "Описание, Контекст, Ожидаемый результат. Read-only; does not load comments, context_files, "
        "acceptance criteria, or nested links, and does not replace context.build for doing the work. "
        "When board is omitted, infers it from the task key."
    ),
)
def task_inspect(key: str, board: str | None = None, max_chars: int = 2500) -> dict[str, Any]:
    project_root = default_project_root()
    resolved_board = _resolve_board(project_root, board, key)
    return inspect_task(project_root, key, board=resolved_board, max_chars=max_chars)


@mcp.tool(
    name="task.update",
    description=(
        "Patch fields of an existing git task (title, priority, sprint, assignee, role, model, observers, components, tags, resources, "
        "links, context_files, body sections). patch.sections REPLACES a section's whole text; "
        "patch.append_sections ({header: text}) APPENDS text to the end of a section and keeps what is there — "
        "use it to add a block (e.g. «Наследование» into «Контекст») without losing existing text. "
        "The resulting task must have one known role with a "
        "configured contract. Hard-rejects unknown components/tags, unknown sprint, "
        "resources outside domains/project/resources (each item «<resource>: <action>»), "
        "and assignee/observers outside team roster ids. "
        "Hard-rejects context_files that are missing or outside reusable knowledge dirs. "
        "For status changes use task.set_status. Does not commit/push. "
        "When board is omitted, infers it from the task key."
    ),
)
def task_update(key: str, patch: dict[str, Any], board: str | None = None) -> dict[str, Any]:
    project_root = default_project_root()
    store = _task_store(project_root, board, key)
    allowed = load_allowed_values_from_layout(project_root)
    role_contracts = load_role_contracts_from_layout(project_root)
    people = assignable_ids(load_team_roster_from_layout(project_root))
    return _git_task_result(
        store.update(
            key,
            patch,
            allowed=allowed,
            role_contracts=role_contracts,
            people=people,
            resource_actions=_resource_actions(store),
            model_tiers=_model_tiers(project_root),
        ),
        store,
    )


@mcp.tool(
    name="task.set_status",
    description=(
        "Change a git task status with transition validation (open/in_progress/need_info/closed). "
        "Closing sets resolution: done by default, or declined for a justified refusal "
        "(pass resolution only with target=closed); reopening to open clears it. "
        "Rejects disallowed transitions. "
        "Does not commit/push. When board is omitted, infers it from the task key."
    ),
)
def task_set_status(
    key: str, target: str, resolution: str | None = None, board: str | None = None
) -> dict[str, Any]:
    project_root = default_project_root()
    store = _task_store(project_root, board, key)
    return _git_task_result(store.set_status(key, target, resolution=resolution), store)


@mcp.tool(
    name="task.link",
    description=(
        "Add a typed link from one git task to another (stored one-sided on the source as a [[wikilink]]). "
        "relation is one of: depends on, is dependent by, relates, duplicates, revises, continues. "
        "revises / continues carry the decision line: the task revises or continues a decision of the target. "
        "Both tasks must belong to the same board. When board is omitted, infers it from the task keys. "
        "Does not search the backlog and does not create documentation links."
    ),
)
def task_link(
    source_key: str,
    target_key: str,
    relation: str,
    reason: str | None = None,
    read_policy: str | None = None,
    board: str | None = None,
) -> dict[str, Any]:
    project_root = default_project_root()
    store = _task_store(project_root, board, source_key, target_key)
    edge: dict[str, Any] = {"to": f"[[{target_key}]]", "type": relation}
    if reason:
        edge["reason"] = reason
    if read_policy:
        edge["read_policy"] = read_policy
    return _git_task_result(store.add_link(source_key, edge), store)


@mcp.tool(
    name="task.comment",
    description=(
        "Append a dated comment line to the Комментарии section of a git task. "
        "Use for short audit notes or handoff remarks. Does not change other fields or status. "
        "When board is omitted, infers it from the task key."
    ),
)
def task_comment(key: str, text: str, board: str | None = None) -> dict[str, Any]:
    project_root = default_project_root()
    store = _task_store(project_root, board, key)
    return _git_task_result(store.add_comment(key, text), store)


@mcp.tool(
    name="context.build",
    description=(
        "Assemble the working context for one git task: project_map (domains/project/INDEX.md — project facts "
        "and risk steps), resources (summary of domains/project/resources: each thing with its actions — reach, reversibility, commands and the risk-table decision allow/ask/deny), "
        "the task fields/sections, task_resources (the task's resources with the decision of each action), model_tier ({tier, source}: the task's model tier from core/catalogs/models.json — card field `model`, the role's base tier, or the base raised by one for an ask/deny resource), "
        "the configured role contract, context_files (read from the workspace working tree), "
        "shallow summaries of linked tasks, and incoming_links (tasks of the board that link to this one, "
        "e.g. a task that revises its decision), and for a step <parent>.M the parent: goal (Описание), "
        "constraints (Ограничения) and Итог. Read-only; no Tracker, no AI_CONTEXT parsing, no git show. "
        "When board is omitted, infers it from the task key."
    ),
)
def context_build(key: str, board: str | None = None) -> dict[str, Any]:
    project_root = default_project_root()
    resolved_board = _resolve_board(project_root, board, key)
    role_contracts = load_role_contracts_from_layout(project_root)
    return build_task_context(
        project_root, key, board=resolved_board, role_contracts=role_contracts
    )


def _model_tiers(project_root: Path) -> list[str]:
    return model_tier_names(load_models_from_layout(project_root))


def _resource_actions(store: GitTaskStore) -> dict[str, dict[str, str]]:
    resources, _ = load_resources(store.knowledge_root)
    return resource_actions(resources)


def _git_task_result(task: Any, store: GitTaskStore) -> dict[str, Any]:
    payload = task.to_frontmatter_dict()
    payload["links"] = [link.to_dict() for link in task.links]
    payload["context_files"] = [f.to_dict() for f in task.context_files]
    payload["sections"] = dict(task.sections)
    payload["path"] = str(store.task_path(task.key))
    return payload


def main(argv: list[str] | None = None) -> int:
    import argparse
    import os

    from .paths import CORE_ENV, WORKSPACE_ENV

    parser = argparse.ArgumentParser(prog="git-context-server")
    parser.add_argument(
        "--workspace",
        help="Репозиторий с досками и знаниями. По умолчанию — сам репозиторий ArtelFlow.",
    )
    parser.add_argument("--core", help="Папка флоу (роли, каталоги). По умолчанию — core/ этого ArtelFlow.")
    args = parser.parse_args(argv)
    if args.workspace:
        os.environ[WORKSPACE_ENV] = str(Path(args.workspace).resolve())
    if args.core:
        os.environ[CORE_ENV] = str(Path(args.core).resolve())

    _configure_utf8_stdio()
    mcp.run("stdio")
    return 0


def _configure_utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
