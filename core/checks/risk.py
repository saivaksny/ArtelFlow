"""Риск действий по ресурсам проекта — общая часть проверок ArtelFlow.

Таблица — `core/AGENTS.md`, раздел «Риск действий». Ресурс — вещь проекта, файл
`domains/project/resources/*.md` workspace. Риск задаётся не вещи, а действиям с
ней: в frontmatter список `actions`, по строке JSON на действие —
`{"action": ..., "reach": ..., "reversibility": ..., "commands": [...]}`.
Модуль без зависимостей: его копируют в адаптеры платформ и запускают системным python.

Решения:
  allow — рутина по плану;
  ask   — подтверждение конкретного действия;
  deny  — готовит агент, делает человек.

Проверки не перехватывают команды сами: адаптер переводит `guarded_rules` в
права платформы агента (у Claude — permissions в .claude/settings.json).
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

RESOURCES_DIR = Path("domains") / "project" / "resources"
HIGH_REACH = ("users", "external")
REACH = ("me", "team", "users", "external")
REVERSIBILITY = ("reversible", "costly", "irreversible")

_FRONTMATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*\n", re.DOTALL)


MARKER = ".artelflow.json"


def artelflow_root() -> Path:
    """Корень ArtelFlow: этот файл лежит в core/checks/."""
    return Path(__file__).resolve().parents[2]


def find_marker(project: Path | None = None) -> tuple[Path, dict] | None:
    """Указатель `.artelflow.json` от папки проекта вверх: папка указателя и его поля."""
    start = (project or Path(os.environ.get("ARTELFLOW_PROJECT") or Path.cwd())).resolve()
    for folder in (start, *start.parents):
        marker = folder / MARKER
        if marker.is_file():
            data = json.loads(marker.read_text(encoding="utf-8"))
            return folder, data if isinstance(data, dict) else {}
    return None


def workspace_dir(project: Path | None = None) -> Path:
    """Workspace — как у MCP (mcp/src/git_context_mcp/paths.py): ARTELFLOW_WORKSPACE,
    иначе поле `workspace` указателя проекта, иначе сам ArtelFlow."""
    value = os.environ.get("ARTELFLOW_WORKSPACE")
    if value:
        return Path(value).resolve()
    found = find_marker(project)
    if found and found[1].get("workspace"):
        return (found[0] / found[1]["workspace"]).resolve()
    return artelflow_root()


def artelflow_home(project: Path | None = None, fallback: Path | None = None) -> Path | None:
    """Папка ArtelFlow: ARTELFLOW_HOME, иначе поле `artelflow` указателя проекта, иначе fallback.

    Скрипты из клона ArtelFlow передают fallback=artelflow_root(); копия в плагине —
    нет: её папка не репозиторий команды.
    """
    value = os.environ.get("ARTELFLOW_HOME")
    if value:
        return Path(value).resolve()
    found = find_marker(project)
    if found and found[1].get("artelflow"):
        return (found[0] / found[1]["artelflow"]).resolve()
    return fallback


def decision(reach: str | None, reversibility: str | None) -> str:
    """Клетка таблицы риска. Неизвестное значение — худший случай."""
    if reach not in REACH or reversibility not in REVERSIBILITY:
        return "deny"
    if reach in HIGH_REACH:
        return "ask" if reversibility == "reversible" else "deny"
    return "ask" if reversibility == "irreversible" else "allow"


def load_resources(workspace: Path) -> list[dict]:
    """Ресурсы workspace: имя, путь и действия. Неразобранная строка действия — действие
    без ступеней, то есть худший случай."""
    folder = workspace / RESOURCES_DIR
    if not folder.is_dir():
        return []
    resources = []
    for path in sorted(folder.glob("*.md")):
        if path.name.startswith(("_", ".")):
            continue
        resources.append(
            {
                "name": path.stem,
                "actions": _actions(path.read_text(encoding="utf-8")),
                "path": (RESOURCES_DIR / path.name).as_posix(),
            }
        )
    return resources


def guarded_rules(resources: list[dict]) -> list[dict]:
    """Команды действий, для которых таблица требует ask или deny.

    Вид команды:
      command — начало команды оболочки («parts-deploy deploy»);
      tool    — инструмент агента целиком, например MCP («mcp__server__execute»);
      branch  — ветка репозитория («branch:main»); её защищает сервер (branch protection),
                адаптеры агента её пропускают.
    """
    rules = []
    for resource in resources:
        for action in resource["actions"]:
            verdict = decision(action["reach"], action["reversibility"])
            if verdict == "allow":
                continue
            for command in action["commands"]:
                if command.startswith("branch:"):
                    kind, value = "branch", command.split(":", 1)[1]
                elif command.startswith("mcp__"):
                    kind, value = "tool", command
                else:
                    kind, value = "command", command
                rules.append({"verdict": verdict, "kind": kind, "value": value,
                              "action": action["action"], "resource": resource["path"]})
    return rules


def _actions(text: str) -> list[dict]:
    match = _FRONTMATTER_RE.match(text)
    if not match:
        return []
    actions = []
    for line in match.group(1).splitlines():
        line = line.strip()
        if not line.startswith("- {"):
            continue
        try:
            data = json.loads(line[2:])
        except ValueError:
            data = {}
        commands = data.get("commands") if isinstance(data, dict) else None
        actions.append(
            {
                "action": str(data.get("action") or line[2:]) if isinstance(data, dict) else line[2:],
                "reach": data.get("reach") if isinstance(data, dict) else None,
                "reversibility": data.get("reversibility") if isinstance(data, dict) else None,
                "commands": [str(c) for c in commands] if isinstance(commands, list) else [],
            }
        )
    return actions
