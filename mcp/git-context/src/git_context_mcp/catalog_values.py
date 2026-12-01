from __future__ import annotations

from pathlib import Path
from typing import Any

from .errors import ConfigurationError
from .paths import core_path, workspace_path
from .yaml_support import load_yaml


# Данные проекта лежат в workspace, схема и роли — в core/.
VALUES_RELATIVE_PATH = "domains/project/values.yaml"
TASK_CATALOG_RELATIVE_PATH = "catalogs/task-catalog.yaml"


def load_allowed_values(values_path: Path) -> dict[str, list[str]]:
    """Read the allowed components/tags values from a values.yaml file."""
    if not values_path.exists():
        raise ConfigurationError(f"values.yaml not found: {values_path}")

    data = load_yaml(values_path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise ConfigurationError("values.yaml must be a mapping with components and tags.")

    return {
        "components": _value_list(data.get("components"), "components"),
        "tags": _value_list(data.get("tags"), "tags"),
    }


def load_allowed_values_from_layout(project_root: Path) -> dict[str, list[str]]:
    """Components и tags проекта: workspace/domains/project/values.yaml. Файла нет — списки пусты."""
    values_path = (workspace_path(project_root) / VALUES_RELATIVE_PATH).resolve()
    if not values_path.exists():
        return {"components": [], "tags": []}
    return load_allowed_values(values_path)


def load_default_board(boards_dir: Path) -> str:
    """Доска по умолчанию: единственная в boards/, иначе та, у которой в _meta.yaml `default: true`."""
    metas = sorted(boards_dir.glob("*/_meta.yaml"))
    if not metas:
        raise ConfigurationError(f"Нет ни одной доски: {boards_dir}/<KEY>/_meta.yaml.")
    if len(metas) == 1:
        return metas[0].parent.name
    defaults = []
    for meta in metas:
        data = load_yaml(meta.read_text(encoding="utf-8")) or {}
        if isinstance(data, dict) and data.get("default") is True:
            defaults.append(meta.parent.name)
    if len(defaults) == 1:
        return defaults[0]
    names = ", ".join(meta.parent.name for meta in metas)
    raise ConfigurationError(
        f"Досок несколько ({names}), а `default: true` стоит у {len(defaults)}: "
        "передай board или оставь `default: true` в _meta.yaml ровно одной доски."
    )


def load_default_board_from_layout(project_root: Path) -> str:
    return load_default_board(workspace_path(project_root) / "boards")


def load_role_contracts(catalog_path: Path) -> dict[str, str]:
    """Read required task roles and their contract paths from task-catalog.yaml."""
    if not catalog_path.exists():
        raise ConfigurationError(f"task-catalog.yaml not found: {catalog_path}")

    data = load_yaml(catalog_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ConfigurationError("task-catalog.yaml must be a mapping.")

    fields = data.get("fields")
    role_field = fields.get("role") if isinstance(fields, dict) else None
    values = role_field.get("allowed_values") if isinstance(role_field, dict) else None
    if not isinstance(values, list) or not values:
        raise ConfigurationError(
            "task-catalog.yaml requires fields.role.allowed_values with role contracts."
        )

    contracts: dict[str, str] = {}
    for index, item in enumerate(values):
        if not isinstance(item, dict):
            raise ConfigurationError(
                f"task-catalog.yaml: fields.role.allowed_values[{index}] must be a mapping."
            )
        value = item.get("value")
        contract = item.get("contract")
        if not isinstance(value, str) or not value.strip():
            raise ConfigurationError(
                f"task-catalog.yaml: fields.role.allowed_values[{index}].value is required."
            )
        if not isinstance(contract, str) or not contract.strip():
            raise ConfigurationError(
                f"task-catalog.yaml: role {value!r} requires a non-empty contract path."
            )
        contracts[value.strip()] = contract.strip()
    return contracts


def load_role_contracts_from_layout(project_root: Path) -> dict[str, str]:
    """Read role contracts (paths relative to core) from the ArtelFlow core task catalog."""
    catalog_path = (core_path(project_root) / TASK_CATALOG_RELATIVE_PATH).resolve()
    return load_role_contracts(catalog_path)


def find_unknown(values: list[str], allowed: list[str]) -> list[str]:
    """Return values that are not in the allowed list, preserving order, de-duplicated."""
    allowed_set = set(allowed)
    unknown: list[str] = []
    for value in values:
        if value not in allowed_set and value not in unknown:
            unknown.append(value)
    return unknown


def _value_list(raw: Any, field_name: str) -> list[str]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ConfigurationError(f"values.yaml: {field_name} must be a list.")

    values: list[str] = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ConfigurationError(
                f"values.yaml: {field_name}[{index}] must be a mapping with a value."
            )
        value = item.get("value")
        if not isinstance(value, str) or not value.strip():
            raise ConfigurationError(
                f"values.yaml: {field_name}[{index}].value must be a non-empty string."
            )
        values.append(value.strip())

    return values
