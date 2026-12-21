from __future__ import annotations

from pathlib import Path
from typing import Any

from ..errors import GitTaskError
from ..knowledge import KnowledgeRepo
from ..executors import build_executors
from ..models import load_models, resolve_model_tier
from ..paths import core_path
from ..project_map import (
    PROJECT_MAP_PATH,
    load_project_map,
    load_resources,
    ref_decision,
    resource_actions,
    split_resource_ref,
)
from .format import TaskFile, parent_key
from .store import GitTaskStore


def build_task_context(
    project_root: Path,
    key: str,
    board: str = "MAIN",
    role_contracts: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Assemble the working context for one git task.

    Read-only projection over the task store: the task itself, the content of its
    context_files (read from the workspace working tree) and shallow summaries of
    linked tasks.
    Unlike the Tracker build_context, there is no AI_CONTEXT parsing and no git show.
    """
    repo = KnowledgeRepo.from_default_layout(project_root=project_root)
    store = GitTaskStore.from_default_layout(project_root, board=board)
    task = store.read(key)
    if role_contracts is None:
        raise GitTaskError("Role contracts are required to build task context.")

    warnings: list[str] = []
    parent = _parent_payload(store, task)
    if parent is None and parent_key(task.key) is not None:
        warnings.append(f"Родитель {parent_key(task.key)} не найден: цель и ограничения целого неизвестны.")
    project_map = load_project_map(repo.repo_path)
    if project_map is None:
        warnings.append(
            f"Карты проекта нет ({PROJECT_MAP_PATH}): факты проекта неизвестны — "
            "спроси пользователя или предложи создать карту."
        )
    elif project_map["gaps"]:
        warnings.append(
            "В карте проекта не заполнено: " + "; ".join(g.rstrip(".") for g in project_map["gaps"]) + ". "
            "Узнал это в задаче или от пользователя — запиши в раздел карты вместо метки."
        )
    resources, resource_warnings = load_resources(repo.repo_path)
    warnings.extend(resource_warnings)
    if not resources:
        warnings.append(
            "Ресурсов проекта нет. Перед действием на окружении пользователей, базе или внешнем "
            "канале спроси пользователя один раз и запиши ресурс (core/catalogs/risk.md)."
        )

    task_resources = _task_resources(task, resource_actions(resources))
    models = load_models(core_path(project_root))
    model_tier = None
    executors: list[dict[str, Any]] = []
    if models is None:
        warnings.append("core/catalogs/models.json не найден: уровень задачи неизвестен.")
    else:
        model_tier, tier_warning = resolve_model_tier(
            task.model, task.role, [item["decision"] for item in task_resources], models
        )
        if tier_warning:
            warnings.append(tier_warning)
        executors, executor_warning = build_executors(project_root, (model_tier or {}).get("tier"), models)
        if executor_warning:
            warnings.append(executor_warning)

    return {
        "project_map": project_map,
        "resources": resources,
        "role_contract": _load_role_contract(core_path(project_root), task, role_contracts),
        "task": _task_payload(task),
        "task_resources": task_resources,
        "model_tier": model_tier,
        "executors": executors,
        "context_files": _load_context_files(repo, task),
        "parent": parent,
        "links": _shallow_links(store, task),
        "incoming_links": _incoming_links(store, task),
        "warnings": warnings,
    }


PARENT_SECTIONS = ("Описание", "Ограничения", "Итог")


def _parent_payload(store: GitTaskStore, task: TaskFile) -> dict[str, Any] | None:
    """Goal, constraints and Итог of the parent for a child task (key <parent>.M)."""
    key = parent_key(task.key)
    if key is None:
        return None
    try:
        parent = store.read(key)
    except GitTaskError:
        return None
    return {
        "key": parent.key,
        "title": parent.title,
        "status": parent.status,
        "sections": {h: parent.sections[h] for h in PARENT_SECTIONS if parent.sections.get(h)},
    }


def _task_resources(task: TaskFile, actions: dict[str, dict[str, str]]) -> list[dict[str, Any]]:
    """Ресурсы карточки с решением allow/ask/deny; неизвестное — худший случай."""
    items: list[dict[str, Any]] = []
    for ref in task.resources:
        name, action = split_resource_ref(ref)
        items.append({"resource": name, "action": action, "decision": ref_decision(ref, actions)})
    return items


def _incoming_links(store: GitTaskStore, task: TaskFile) -> list[dict[str, Any]]:
    """Links that other tasks of the board hold to this one (the reverse side).

    A link is stored one-sided on its source task, so «X revises this task» is only
    visible by scanning the board.
    """
    incoming: list[dict[str, Any]] = []
    for other in store.list():
        if other.key == task.key:
            continue
        for link in other.links:
            if _strip_wikilink(link.to) != task.key:
                continue
            incoming.append(
                {
                    "from": other.key,
                    "type": link.type,
                    "reason": link.reason,
                    "summary": {"title": other.title, "status": other.status, "sprint": other.sprint},
                }
            )
    return incoming


def _load_role_contract(
    core_root: Path,
    task: TaskFile,
    role_contracts: dict[str, str],
) -> dict[str, Any]:
    role = task.role.strip() if isinstance(task.role, str) else None
    if not role:
        raise GitTaskError(f"Task {task.key} has no role.")
    contract_path = role_contracts.get(role)
    if contract_path is None:
        raise GitTaskError(f"Task {task.key} has unknown role: {role!r}.")

    target = (core_root / contract_path).resolve()
    try:
        target.relative_to(core_root)
    except ValueError as exc:
        raise GitTaskError(f"Unsafe role contract path: {contract_path}") from exc
    if not target.is_file():
        raise GitTaskError(f"Role contract not found: {contract_path}")
    return {
        "role": role,
        "path": contract_path,
        "loaded": True,
        "text": target.read_text(encoding="utf-8"),
    }


def _load_context_files(repo: KnowledgeRepo, task: TaskFile) -> list[dict[str, Any]]:
    loaded: list[dict[str, Any]] = []
    for entry in task.context_files:
        item: dict[str, Any] = {"path": entry.path, "reason": entry.reason}
        target = (repo.repo_path / entry.path).resolve()
        try:
            target.relative_to(repo.repo_path)
        except ValueError:
            loaded.append({**item, "loaded": False, "error": "unsafe path"})
            continue
        if target.exists():
            loaded.append({**item, "loaded": True, "text": target.read_text(encoding="utf-8")})
        else:
            loaded.append({**item, "loaded": False, "error": "not found"})
    return loaded


def _shallow_links(store: GitTaskStore, task: TaskFile) -> list[dict[str, Any]]:
    links: list[dict[str, Any]] = []
    for link in task.links:
        target_key = _strip_wikilink(link.to)
        summary: dict[str, Any] | None = None
        try:
            target = store.read(target_key)
            summary = {"title": target.title, "status": target.status, "sprint": target.sprint}
        except GitTaskError:
            summary = None
        links.append(
            {
                "to": target_key,
                "type": link.type,
                "reason": link.reason,
                "read_policy": link.read_policy,
                "summary": summary,
            }
        )
    return links


def _task_payload(task: TaskFile) -> dict[str, Any]:
    payload = task.to_frontmatter_dict()
    payload["sections"] = dict(task.sections)
    return payload


def _strip_wikilink(value: str) -> str:
    stripped = value.strip()
    if stripped.startswith("[[") and stripped.endswith("]]"):
        return stripped[2:-2].strip()
    return stripped
