"""Карта проекта и ресурсы из workspace.

Карта — `domains/project/INDEX.md`: факты проекта. Ресурсы —
`domains/project/resources/*.md`: вещи проекта; риск задан действиям с ними
(`actions` во frontmatter). Ступени и таблица — `core/catalogs/risk.md`;
решение считается так же, как в `core/checks/risk.py`.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .yaml_support import load_yaml

PROJECT_MAP_PATH = "domains/project/INDEX.md"
RESOURCES_DIR = "domains/project/resources"

REACH = ("me", "team", "users", "external")
REVERSIBILITY = ("reversible", "costly", "irreversible")

_FRONTMATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*\n", re.DOTALL)
_TITLE_RE = re.compile(r"^#\s+(.+)$", re.MULTILINE)


GAP_MARK = "> не заполнено"


def map_gaps(text: str) -> list[str]:
    """Пробелы карты: строки `> не заполнено — …` с названием раздела."""
    gaps, section = [], None
    for line in text.splitlines():
        if line.startswith("## "):
            section = line[3:].strip()
        elif line.strip().startswith(GAP_MARK):
            hint = line.strip()[len(GAP_MARK):].lstrip(" —-")
            gaps.append(f"{section}: {hint}" if section else hint)
    return gaps


def load_project_map(workspace: Path) -> dict[str, Any] | None:
    target = (workspace / PROJECT_MAP_PATH).resolve()
    if not target.is_file():
        return None
    text = target.read_text(encoding="utf-8")
    return {"path": PROJECT_MAP_PATH, "text": text, "gaps": map_gaps(text)}


def decision(reach: Any, reversibility: Any) -> str:
    """Клетка таблицы риска: allow, ask или deny. Неизвестное значение — худший случай."""
    if reach not in REACH or reversibility not in REVERSIBILITY:
        return "deny"
    if reach in ("users", "external"):
        return "ask" if reversibility == "reversible" else "deny"
    return "ask" if reversibility == "irreversible" else "allow"


def load_resources(workspace: Path) -> tuple[list[dict[str, Any]], list[str]]:
    """Сводка ресурсов для context.build и предупреждения о неверных значениях."""
    resources: list[dict[str, Any]] = []
    warnings: list[str] = []
    folder = workspace / RESOURCES_DIR
    if not folder.is_dir():
        return resources, warnings

    for path in sorted(folder.glob("*.md")):
        if path.name.startswith(("_", ".")):
            continue
        relative = f"{RESOURCES_DIR}/{path.name}"
        text = path.read_text(encoding="utf-8")
        match = _FRONTMATTER_RE.match(text)
        data = load_yaml(match.group(1)) if match else None
        raw_actions = data.get("actions") if isinstance(data, dict) else None
        if not isinstance(raw_actions, list) or not raw_actions:
            warnings.append(
                f"Ресурс {relative}: нет списка actions — действия с ним считай самой рискованной ступенью."
            )
            raw_actions = []

        actions = []
        for index, raw in enumerate(raw_actions):
            item = raw if isinstance(raw, dict) else {}
            commands = item.get("commands")
            action = {
                "action": str(item.get("action") or f"действие {index + 1}"),
                "reach": item.get("reach"),
                "reversibility": item.get("reversibility"),
                "commands": [str(c) for c in commands] if isinstance(commands, list) else [],
            }
            action["decision"] = decision(action["reach"], action["reversibility"])
            for field, allowed in (("reach", REACH), ("reversibility", REVERSIBILITY)):
                if action[field] not in allowed:
                    warnings.append(
                        f"Ресурс {relative}, «{action['action']}»: {field}={action[field]!r}, "
                        f"допустимо: {', '.join(allowed)}. Пока не исправлено — самая рискованная ступень."
                    )
            actions.append(action)

        title_match = _TITLE_RE.search(text[match.end():] if match else text)
        resources.append(
            {
                "name": path.stem,
                "title": title_match.group(1).strip() if title_match else path.stem,
                "actions": actions,
                "path": relative,
            }
        )
    return resources, warnings


def resource_actions(resources: list[dict[str, Any]]) -> dict[str, dict[str, str]]:
    """Ресурс -> {действие: решение allow/ask/deny}: по нему сверяется поле resources карточки."""
    return {
        item["name"]: {action["action"]: action["decision"] for action in item["actions"]}
        for item in resources
    }


def ref_decision(ref: str, actions: dict[str, dict[str, str]]) -> str:
    """Решение строки «ресурс: действие»; неизвестный ресурс или действие — худший случай."""
    name, action = split_resource_ref(ref)
    return actions.get(name, {}).get(action or "", "deny")


def split_resource_ref(ref: str) -> tuple[str, str | None]:
    """«prod-db: миграция схемы» -> ("prod-db", "миграция схемы"); без действия — (имя, None)."""
    name, sep, action = ref.partition(":")
    return name.strip(), (action.strip() or None) if sep else None
