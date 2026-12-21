#!/usr/bin/env python3
"""Хук Claude Code SessionStart: называет папки ArtelFlow и workspace, пробелы карты проекта и подаёт core/AGENTS.md с ролью ведущего.

Правила доходят до каждой сессии без копии AGENTS.md в проекте: сборка кладёт файл
в плагин, обновление приходит с обновлением плагина. Папки берутся из ARTELFLOW_HOME,
ARTELFLOW_WORKSPACE и указателя `.artelflow.json` проекта (CLAUDE_PROJECT_DIR).
"""
import json
import os
import sys
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN / "checks"))

from risk import artelflow_home, find_marker, workspace_dir  # noqa: E402

AGENTS = PLUGIN / "core" / "AGENTS.md"
LEAD = PLUGIN / "core" / "roles" / "lead-agent.md"  # основная сессия — всегда ведущий
PLATFORM_MODELS = PLUGIN / "core" / "catalogs" / "platform-models.json"  # уровень → модель Claude, кладёт сборка
MAP = "domains/project/INDEX.md"
GAP_MARK = "> не заполнено"


def places() -> str:
    project = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path.cwd())
    home = artelflow_home(project)
    has_workspace = os.environ.get("ARTELFLOW_WORKSPACE") or (find_marker(project) or (None, {}))[1].get("workspace")
    lines = [
        f"- ArtelFlow: `{home.as_posix()}`" if home else
        "- ArtelFlow: не задан — нужна переменная ARTELFLOW_HOME или поле `artelflow` в `.artelflow.json` проекта (INSTALL.md)",
        f"- workspace: `{workspace_dir(project).as_posix()}`" if has_workspace else
        "- workspace: не задан — установка не закончена: продолжи по INSTALL.md ArtelFlow, часть 2",
    ]
    gaps = map_gaps(workspace_dir(project) / MAP) if has_workspace else []
    if gaps:
        lines.append(
            f"- в карте `{MAP}` не заполнено: {', '.join(gaps)}. Узнал это в задаче или от "
            "пользователя — запиши в раздел вместо метки `> не заполнено`."
        )
    return "\n".join(lines)


def map_gaps(path: Path) -> list[str]:
    """Разделы карты, в которых осталась метка `> не заполнено`."""
    if not path.is_file():
        return []
    gaps, section = [], None
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            section = line[3:].strip()
        elif line.strip().startswith(GAP_MARK) and section and section not in gaps:
            gaps.append(section)
    return gaps


def models_line() -> str:
    """Та же строка, что build.models_line: какая модель у каждого уровня."""
    if not PLATFORM_MODELS.is_file():
        return ""
    mapping = json.loads(PLATFORM_MODELS.read_text(encoding="utf-8"))
    pairs = ", ".join(f"{tier} — {model}" for tier, model in mapping.items())
    return f"\n\nМодели уровней на этой платформе (уровни ролей и агентов — `core/catalogs/models.json`): {pairs}."


def executors_table() -> str:
    """Таблица исполнителей реестра машины `<ArtelFlow>/local/executors.json`; без реестра — пусто."""
    home = artelflow_home(Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path.cwd()))
    path = home / "local" / "executors.json" if home else None
    if not path or not path.is_file():
        return ""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        rows = [
            f"| {name} | {item['runner']} | {item['model']} | {item['tier']} | {item['pool']} | {', '.join(item.get('can', []))} |"
            for name, item in data["executors"].items()
        ]
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        return f"\n\nРеестр исполнителей `{path.as_posix()}` не разобран ({error!r}): исправь файл."
    prefer = ", ".join(data.get("prefer", [])) or "не задан"
    return (
        f"\n\nИсполнители машины (`{path.as_posix()}`), порядок источников оплаты: {prefer}.\n\n"
        "| id | runner | модель | уровень | pool | умения |\n|---|---|---|---|---|---|\n" + "\n".join(rows)
    )


def models_section() -> str:
    """Таблица исполнителей, если есть реестр; иначе строка моделей уровней платформы."""
    return executors_table() or models_line()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    text = AGENTS.read_text(encoding="utf-8")
    lead = LEAD.read_text(encoding="utf-8")
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "SessionStart",
        "additionalContext": f"Папки ArtelFlow этого проекта:\n{places()}\n\nПравила ArtelFlow (core/AGENTS.md):\n\n{text}"
                             f"\n\nТвоя роль (core/roles/lead-agent.md):\n\n{lead}{models_section()}",
    }}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
