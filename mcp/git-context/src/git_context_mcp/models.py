"""Уровни моделей: данные из `core/catalogs/models.json`, уровень задачи — функция над карточкой.

Ядро называет только уровни; в коде нет ни уровней, ни базовых уровней ролей. Порядок
уровней — порядок ключей `tiers` в файле: от сильного к слабому.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .errors import ConfigurationError
from .paths import core_path

MODELS_RELATIVE_PATH = "catalogs/models.json"
SESSION = "session"
RAISING_DECISIONS = ("ask", "deny")


def load_models(core_root: Path) -> dict[str, Any] | None:
    """Содержимое models.json или None, если файла нет."""
    path = core_root / MODELS_RELATIVE_PATH
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise ConfigurationError(f"{path}: не JSON ({error})") from error
    tiers = data.get("tiers") if isinstance(data, dict) else None
    if not isinstance(tiers, dict) or not tiers:
        raise ConfigurationError(f"{path}: нужен непустой объект tiers")
    if not isinstance(data.get("roles", {}), dict):
        raise ConfigurationError(f"{path}: roles должен быть объектом")
    return data


def load_models_from_layout(project_root: Path) -> dict[str, Any] | None:
    return load_models(core_path(project_root))


def model_tier_names(models: dict[str, Any] | None) -> list[str]:
    """Допустимые значения поля `model` карточки; без models.json — пусто."""
    return list(models["tiers"]) if models else []


def resolve_model_tier(
    model: str | None,
    role: str | None,
    resource_decisions: list[str],
    models: dict[str, Any],
) -> tuple[dict[str, str] | None, str | None]:
    """Уровень задачи и его источник; вторым значением — предупреждение, если уровня нет.

    Поле `model` карточки; иначе базовый уровень роли, поднятый на один при решении
    ask/deny у ресурса карточки, не выше сильнейшего уровня; у роли `session` — `session`.
    """
    if model:
        return {"tier": model, "source": "card"}, None
    base = models.get("roles", {}).get(role or "")
    if base is None:
        return None, f"Роли {role!r} нет в models.json (roles): уровень задачи неизвестен."
    if base == SESSION:
        return {"tier": SESSION, "source": "role"}, None
    order = list(models["tiers"])[::-1]  # от слабого к сильному
    if base not in order:
        return None, f"Уровень роли {role!r} в models.json ({base!r}) не из tiers: уровень задачи неизвестен."
    if any(d in RAISING_DECISIONS for d in resource_decisions):
        raised = order[min(order.index(base) + 1, len(order) - 1)]
        if raised != base:
            return {"tier": raised, "source": "raised"}, None
    return {"tier": base, "source": "role"}, None
