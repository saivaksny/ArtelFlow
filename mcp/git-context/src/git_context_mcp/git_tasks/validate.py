from __future__ import annotations

from ..catalog_values import find_unknown
from ..errors import GitTaskError
from .format import DEFAULT_STATUSES, BoardMeta


# Allowed status transitions. Status workflow semantics:
# start_progress / need_info / close / reopen.
TRANSITIONS: dict[str, set[str]] = {
    "open": {"in_progress", "need_info", "closed"},
    "in_progress": {"need_info", "closed", "open"},
    "need_info": {"in_progress", "open", "closed"},
    "closed": {"open"},
}


def validate_status(status: str) -> None:
    if status not in DEFAULT_STATUSES:
        raise GitTaskError(
            f"Unknown status: {status!r}. Allowed: {', '.join(DEFAULT_STATUSES)}."
        )


def validate_transition(current: str, target: str) -> None:
    validate_status(current)
    validate_status(target)
    if current == target:
        return
    if target not in TRANSITIONS.get(current, set()):
        raise GitTaskError(f"Transition {current} -> {target} is not allowed.")


def validate_unknown_values(
    components: list[str],
    tags: list[str],
    allowed: dict[str, list[str]],
) -> None:
    """Hard-reject components/tags outside values.yaml, mirroring create_task."""
    errors: list[str] = []
    unknown_components = find_unknown(components, allowed.get("components", []))
    if unknown_components:
        errors.append(f"components вне values.yaml: {', '.join(unknown_components)}")
    unknown_tags = find_unknown(tags, allowed.get("tags", []))
    if unknown_tags:
        errors.append(f"tags вне values.yaml: {', '.join(unknown_tags)}")
    if errors:
        raise GitTaskError(
            "; ".join(errors)
            + ". Добавь значение в domains/project/values.yaml workspace "
            "отдельным коммитом пользователя."
        )


def validate_people(assignee: str | None, observers: list[str], people: list[str]) -> None:
    """Hard-reject assignee/observers outside the team roster ids."""
    unknown = [value for value in ([assignee] if assignee else []) + observers if value not in people]
    if unknown:
        allowed = ", ".join(people) or "(нет участников)"
        raise GitTaskError(
            f"Unknown people: {', '.join(unknown)}. Allowed ids from "
            f"domains/project/team.md: {allowed}; assignee may be null."
        )


def validate_sprint(sprint: str | None, meta: BoardMeta) -> None:
    if sprint is None:
        return
    known = meta.sprint_names()
    if sprint not in known:
        allowed = ", ".join(known) if known else "(нет спринтов)"
        raise GitTaskError(
            f"Unknown sprint: {sprint!r}. Allowed: {allowed} or null for backlog."
        )


def validate_role(role: str | None, role_contracts: dict[str, str]) -> str:
    if role is None or not role.strip():
        raise GitTaskError("Task requires one role from task-catalog.yaml.")
    normalized = role.strip()
    if normalized not in role_contracts:
        allowed = ", ".join(role_contracts) or "(нет настроенных ролей)"
        raise GitTaskError(f"Unknown role: {normalized!r}. Allowed: {allowed}.")
    return normalized
