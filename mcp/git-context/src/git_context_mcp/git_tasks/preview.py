from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from ..errors import GitTaskError
from ..project_map import ref_decision
from . import validate
from .format import DEFAULT_PRIORITIES, BoardMeta, ContextFile, resource_list, validate_priority
from .store import DRAFT_SECTION_MAP

KNOWLEDGE_WORKFLOW = "core/workflows/writing-for-agents.md"
KNOWLEDGE_TARGET_DIRS = ("domains/", "research/", "artifacts/")
_EXTERNAL_LOCAL_REF_RE = re.compile(
    r"(?i)([A-Z]:\\[^\s`]+|(?:\.\.[\\/])+[^\s`]+|[^\s`]*\\[^\s`]+)"
)


def build_task_preview(
    draft: dict[str, Any],
    allowed: dict[str, list[str]] | None,
    role_contracts: dict[str, str],
    meta: BoardMeta,
    team_roster: list[dict[str, Any]] | None = None,
    knowledge_root: Path | None = None,
    resource_actions: dict[str, dict[str, str]] | None = None,
    model_tiers: list[str] | None = None,
) -> dict[str, Any]:
    """Validate a task draft and build a human-readable preview without writing.

    Mirrors task_payload.prepare_task_payload: it does not create the task, does not
    generate meaning, and always returns requires_confirmation=true on success.
    The numeric key is assigned only at create time.
    """
    title = draft.get("title")
    if not isinstance(title, str) or not title.strip():
        raise GitTaskError("Draft requires a non-empty title.")

    status = draft.get("status") or "open"
    validate.validate_status(status)
    priority = validate_priority(draft.get("priority", "normal"))

    components = _str_list(draft.get("components"), "components")
    tags = _str_list(draft.get("tags"), "tags")
    if allowed is not None:
        validate.validate_unknown_values(components, tags, allowed)
    model = _opt(draft.get("model"))
    if model_tiers is not None:
        validate.validate_model(model, model_tiers)
    resources = resource_list(draft.get("resources"))
    if resource_actions is not None:
        validate.validate_resources(resources, resource_actions)

    # как в task.create: нет поля — текущий спринт; бэклог только явным sprint: null
    sprint = _opt(draft["sprint"]) if "sprint" in draft else meta.current_sprint
    validate.validate_sprint(sprint, meta)
    role = validate.validate_role(_opt(draft.get("role")), role_contracts)

    lines = [
        f"Задача: {title.strip()}",
        f"Борд: {meta.board}",
        f"Статус: {status}",
        f"Приоритет: {priority}",
        f"Спринт: {sprint or 'бэклог'}",
        f"Роль: {role}",
    ]
    if model:
        lines.append(f"Модель: {model}")
    assignee = _opt(draft.get("assignee"))
    if assignee:
        lines.append(f"Исполнитель: {assignee}")
    if components:
        lines.append("Компоненты: " + ", ".join(components))
    if tags:
        lines.append("Теги: " + ", ".join(tags))
    if resources:
        lines.append("Ресурсы: " + ", ".join(_with_decision(ref, resource_actions) for ref in resources))

    present_sections = [header for field_name, header in DRAFT_SECTION_MAP if field_name in draft]
    if present_sections:
        lines.append("Секции: " + ", ".join(present_sections))

    links = draft.get("links") or []
    if links:
        lines.append(f"Связи: {len(links)}")
    context_files = _context_files(draft)
    if context_files:
        lines.append(
            "Контекстные файлы: " + ", ".join(entry.path for entry in context_files)
        )
    lines.append("Knowledge gate: проверь reusable knowledge до создания задачи.")
    parent = _opt(draft.get("parent"))
    if parent:
        lines.append(f"Родитель: {parent}")
        lines.append(f"Ключ: будет сгенерирован при создании ({parent}.M).")
    else:
        lines.append("Ключ: будет сгенерирован при создании (<BOARD>-N).")
    living_context = _living_context(meta, allowed, role_contracts, team_roster)
    # ресурс -> {действие: решение}: из них берутся строки поля resources
    living_context["valid_resources"] = resource_actions or {}
    warnings = _roster_warnings(draft, living_context["available_assignees"])
    warnings += _knowledge_warnings(draft, context_files, knowledge_root)

    return {
        "requires_confirmation": True,
        "board": meta.board,
        "status": status,
        "priority": priority,
        "sprint": sprint,
        "role": role,
        "model": model,
        "components": components,
        "tags": tags,
        "resources": resources,
        "preview": "\n".join(lines),
        "warnings": warnings,
        "living_context": living_context,
        "knowledge_gate": _knowledge_gate(context_files, knowledge_root),
    }


def _with_decision(ref: str, actions: dict[str, dict[str, str]] | None) -> str:
    if actions is None:
        return ref
    return f"{ref} ({ref_decision(ref, actions)})"


def _opt(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    return str(value)


def _str_list(raw: Any, field_name: str) -> list[str]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise GitTaskError(f"{field_name} must be a list.")
    values: list[str] = []
    for index, item in enumerate(raw):
        if not isinstance(item, str) or not item.strip():
            raise GitTaskError(f"{field_name}[{index}] must be a non-empty string.")
        values.append(item.strip())
    return values


def _living_context(
    meta: BoardMeta,
    allowed: dict[str, list[str]] | None,
    role_contracts: dict[str, str],
    team_roster: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    return {
        "current_sprint": meta.current_sprint,
        "valid_priorities": list(DEFAULT_PRIORITIES),
        "valid_components": list((allowed or {}).get("components", [])),
        "valid_tags": list((allowed or {}).get("tags", [])),
        "valid_roles": [
            {"value": role, "contract": contract}
            for role, contract in role_contracts.items()
        ],
        "available_assignees": _available_assignees(team_roster or []),
    }


def _available_assignees(team_roster: list[dict[str, Any]]) -> list[dict[str, Any]]:
    people: list[dict[str, Any]] = []
    for member in team_roster:
        if member.get("type") == "technical_user":
            continue
        member_id = member.get("id")
        display_name = member.get("display_name")
        if not isinstance(member_id, str) or not isinstance(display_name, str):
            continue
        people.append(
            {
                "id": member_id,
                "display_name": display_name,
                "tracker_login": member.get("tracker_login"),
                "roles": list(member.get("roles") or []),
            }
        )
    return people


def _roster_warnings(draft: dict[str, Any], available_assignees: list[dict[str, Any]]) -> list[str]:
    known = _known_people_values(available_assignees)
    warnings: list[str] = []

    assignee = _opt(draft.get("assignee"))
    if assignee and assignee not in known:
        warnings.append(
            f"assignee не найден в living_context.available_assignees: {assignee}. "
            "Выбери исполнителя из living_context или оставь assignee пустым и укажи role."
        )

    for observer in _str_list(draft.get("observers"), "observers"):
        if observer not in known:
            warnings.append(
                f"observer не найден в living_context.available_assignees: {observer}. "
                "Выбери наблюдателя из living_context или убери его из observers."
            )
    return warnings


def _context_files(draft: dict[str, Any]) -> list[ContextFile]:
    raw = draft.get("context_files") or []
    if not isinstance(raw, list):
        raise GitTaskError("context_files must be a list.")
    return [ContextFile.from_dict(item) for item in raw]


def _knowledge_gate(
    context_files: list[ContextFile],
    knowledge_root: Path | None,
) -> dict[str, Any]:
    return {
        "workflow": KNOWLEDGE_WORKFLOW,
        "rule": (
            "External/local sources are input, not final references. "
            "Reusable knowledge must live in workspace before task creation."
        ),
        "target_dirs": list(KNOWLEDGE_TARGET_DIRS),
        "context_files_policy": "Use only existing files inside workspace.",
        "context_files": [
            _context_file_status(entry, knowledge_root) for entry in context_files
        ],
        "preview_block_template": {
            "reused": ["domains/..."],
            "created_or_updated": ["domains/..."],
            "ignored": ["<source> — <reason>"],
        },
    }


def _knowledge_warnings(
    draft: dict[str, Any],
    context_files: list[ContextFile],
    knowledge_root: Path | None,
) -> list[str]:
    warnings: list[str] = []
    for entry in context_files:
        status = _context_file_status(entry, knowledge_root)
        if not status["valid"]:
            warnings.append(
                f"Knowledge gate: context_files содержит путь вне workspace: {entry.path}. "
                "Сначала перенеси знание в domains/, research/ или artifacts/."
            )
        elif status["exists"] is False:
            warnings.append(
                f"Knowledge gate: context_files не найден в workspace: {entry.path}. "
                "Сначала создай/обнови knowledge-файл или убери ссылку."
            )

    external_refs = _external_local_refs(draft)
    if external_refs:
        warnings.append(
            "Knowledge gate: в draft найдены локальные/внешние пути вне workspace: "
            + ", ".join(external_refs[:5])
            + ". Если это reusable knowledge, перенеси актуальную часть в knowledge repo."
        )

    if not context_files and _looks_like_knowledge_task(draft):
        warnings.append(
            "Knowledge gate: для продуктовой/backend/design задачи context_files пустой. "
            "Если задача опирается на существующие знания, добавь файлы из workspace; "
            "если знаний нет — явно создай их или оставь причину в preview."
        )
    return warnings


def _context_file_status(entry: ContextFile, knowledge_root: Path | None) -> dict[str, Any]:
    valid = _is_agent_knowledge_relative_path(entry.path)
    exists: bool | None = None
    if valid and knowledge_root is not None:
        target = (knowledge_root / entry.path).resolve()
        exists = target.exists() and target.is_file()
    return {
        "path": entry.path,
        "reason": entry.reason,
        "valid": valid,
        "exists": exists,
    }


def _is_agent_knowledge_relative_path(path: str) -> bool:
    if "\\" in path:
        return False
    if path.startswith("/") or path.startswith("../") or "/../" in path:
        return False
    if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", path):
        return False
    return any(path.startswith(prefix) for prefix in KNOWLEDGE_TARGET_DIRS)


def _external_local_refs(draft: dict[str, Any]) -> list[str]:
    refs: list[str] = []
    fields = (
        "description",
        "context",
        "expected_result",
        "acceptance_criteria",
        "non_goals",
        "constraints",
        "comments",
    )
    for field_name in fields:
        refs.extend(_refs_from_value(draft.get(field_name)))
    return sorted(set(refs))


def _refs_from_value(value: Any) -> list[str]:
    if isinstance(value, str):
        return [match.group(0).rstrip(".,);]") for match in _EXTERNAL_LOCAL_REF_RE.finditer(value)]
    if isinstance(value, list):
        refs: list[str] = []
        for item in value:
            refs.extend(_refs_from_value(item))
        return refs
    return []


def _looks_like_knowledge_task(draft: dict[str, Any]) -> bool:
    components = {value.casefold() for value in _str_list(draft.get("components"), "components")}
    tags = {value.casefold() for value in _str_list(draft.get("tags"), "tags")}
    if components & {"backend", "frontend", "business/analytics", "devops", "ml"}:
        return True
    return bool(tags & {"mvp", "research", "integration", "catalog", "vin"})


def _known_people_values(available_assignees: list[dict[str, Any]]) -> set[str]:
    values: set[str] = set()
    for person in available_assignees:
        # task.create принимает только id — предупреждаем о том же
        value = person.get("id")
        if isinstance(value, str) and value.strip():
            values.add(value.strip())
    return values
