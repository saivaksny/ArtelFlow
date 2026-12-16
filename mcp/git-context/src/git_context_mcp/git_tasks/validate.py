from __future__ import annotations

from ..catalog_values import find_unknown
from ..errors import GitTaskError
from ..project_map import RESOURCES_DIR, split_resource_ref
from .format import DEFAULT_STATUSES, RESOLUTIONS, BoardMeta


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


def validate_resources(refs: list[str], actions: dict[str, dict[str, str]]) -> None:
    """Hard-reject ссылки resources вне ресурсов workspace: «<ресурс>: <действие>»."""
    errors: list[str] = []
    for ref in refs:
        name, action = split_resource_ref(ref)
        if name not in actions:
            known = ", ".join(actions) or "(ресурсов нет)"
            errors.append(f"ресурса {name!r} нет в {RESOURCES_DIR}, есть: {known}")
        elif action is None:
            errors.append(f"{ref!r}: нужно «{name}: <действие>», действия: {', '.join(actions[name])}")
        elif action not in actions[name]:
            errors.append(
                f"у ресурса {name!r} нет действия {action!r}, есть: {', '.join(actions[name])}"
            )
    if errors:
        raise GitTaskError(
            "resources: " + "; ".join(errors) + ". Новый ресурс или действие — отдельной правкой "
            f"{RESOURCES_DIR} по core/catalogs/risk.md."
        )


def validate_model(model: str | None, tiers: list[str]) -> str | None:
    """Поле `model`: ключ из tiers models.json или пусто."""
    if model is None:
        return None
    if model not in tiers:
        allowed = ", ".join(tiers) or "(models.json не найден)"
        raise GitTaskError(f"Unknown model tier: {model!r}. Allowed: {allowed} or no field.")
    return model


def validate_resolution(resolution: str) -> str:
    if resolution not in RESOLUTIONS:
        raise GitTaskError(
            f"Unknown resolution: {resolution!r}. Allowed: {', '.join(RESOLUTIONS)}."
        )
    return resolution
