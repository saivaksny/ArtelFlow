"""Проверка карточек досок workspace по каталогам ядра.

Ошибка — то, что нельзя коммитить: файл не разбирается или повреждён форматтером,
пустые обязательные поля, значения вне каталогов, ресурсы вне workspace, связь на несуществующую задачу.
Карточки берутся из `boards/*/tasks/` workspace, справочники — из `core/catalogs/`.
"""
from __future__ import annotations

import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from ..catalog_values import load_allowed_values_from_layout, load_role_contracts_from_layout
from ..errors import AgentContextError
from ..paths import workspace_path
from ..models import load_models_from_layout, model_tier_names
from ..project_map import load_resources, resource_actions
from ..team_roster import assignable_ids, load_team_roster_from_layout
from . import validate
from .format import DEFAULT_PRIORITIES, DEFAULT_STATUSES, parent_key, parse_task

BOARDS_DIRNAME = "boards"
REQUIRED = ("key", "board", "title", "status", "role", "created_at", "updated_at")
DAMAGE_MARKERS = ("&#x20;",)


@dataclass
class CheckReport:
    checked: int = 0
    errors: list[str] = field(default_factory=list)


def board_task_files(workspace: Path) -> dict[str, list[Path]]:
    """Карточки по доскам: доска — папка boards/<KEY>/ с _meta.yaml."""
    boards: dict[str, list[Path]] = {}
    for meta in sorted((workspace / BOARDS_DIRNAME).glob("*/_meta.yaml")):
        tasks_dir = meta.parent / "tasks"
        files = sorted(p for p in tasks_dir.glob("*.md") if not p.name.endswith(".context.md"))
        boards[meta.parent.name] = files
    return boards


def changed_task_files(workspace: Path) -> set[Path]:
    """Карточки, изменённые относительно HEAD, добавленные в индекс и новые — режим перед коммитом.

    `--cached` нужен для первого коммита: HEAD ещё нет, и diff с HEAD ничего не находит.
    `--relative` даёт пути от workspace, а не от корня репозитория: workspace может
    лежать внутри него, как демо-доска ArtelFlow.
    """
    names: list[str] = []
    for args in (
        ["diff", "--name-only", "--relative", "HEAD", "--", BOARDS_DIRNAME],
        ["diff", "--name-only", "--relative", "--cached", "--", BOARDS_DIRNAME],
        ["ls-files", "--others", "--exclude-standard", "--", BOARDS_DIRNAME],
    ):
        result = subprocess.run(
            ["git", "-C", str(workspace), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        names.extend(result.stdout.split())
    return {(workspace / name).resolve() for name in names if name.endswith(".md")}


def check_cards(project_root: Path, *, only_changed: bool = False) -> CheckReport:
    workspace = workspace_path(project_root)
    role_contracts = load_role_contracts_from_layout(project_root)
    allowed = load_allowed_values_from_layout(project_root)
    people = assignable_ids(load_team_roster_from_layout(project_root))
    actions = resource_actions(load_resources(workspace)[0])
    tiers = model_tier_names(load_models_from_layout(project_root))

    boards = board_task_files(workspace)
    existing = {path.stem for files in boards.values() for path in files}
    selected = changed_task_files(workspace) if only_changed else None

    report = CheckReport()
    for board, files in boards.items():
        for path in files:
            if selected is not None and path.resolve() not in selected:
                continue
            report.checked += 1
            report.errors.extend(
                _check_file(path, board, existing, role_contracts, allowed, people, actions, tiers)
            )
    return report


def _check_file(
    path: Path,
    board: str,
    existing: set[str],
    role_contracts: dict[str, str],
    allowed: dict[str, list[str]],
    people: list[str],
    actions: dict[str, dict[str, str]],
    tiers: list[str],
) -> list[str]:
    name = f"{board}/{path.name}"
    text = path.read_text(encoding="utf-8")
    errors: list[str] = []

    for marker in DAMAGE_MARKERS:
        if marker in text:
            errors.append(f"{name}: найдено {marker!r} — признак повреждения форматтером")
    if any(line.endswith("  ") for line in text.splitlines()):
        errors.append(f"{name}: двойные пробелы в концах строк — признак повреждения")

    try:
        task = parse_task(text)
    except AgentContextError as exc:
        return errors + [f"{name}: не разбирается: {exc}"]

    data = task.to_frontmatter_dict()
    for field_name in REQUIRED:
        if not data.get(field_name):
            errors.append(f"{name}: пустое поле {field_name}")
    if task.key != path.stem:
        errors.append(f"{name}: key={task.key!r} не совпадает с именем файла")
    if task.board != board:
        errors.append(f"{name}: board={task.board!r}, а лежит в доске {board}")
    if task.status not in DEFAULT_STATUSES:
        errors.append(f"{name}: статус {task.status!r} вне схемы")
    if task.priority and task.priority not in DEFAULT_PRIORITIES:
        errors.append(f"{name}: приоритет {task.priority!r} вне схемы")

    checks = [] if not task.role else [lambda: validate.validate_role(task.role, role_contracts)]
    for check in (
        *checks,
        lambda: validate.validate_people(task.assignee, task.observers, people),
        lambda: validate.validate_unknown_values(task.components, task.tags, allowed),
        lambda: validate.validate_resources(task.resources, actions),
        lambda: validate.validate_model(task.model, tiers),
    ):
        try:
            check()
        except AgentContextError as exc:
            errors.append(f"{name}: {exc}")

    parent = parent_key(task.key)
    if parent is not None:
        if parent not in existing:
            errors.append(f"{name}: родитель {parent} не найден")
        elif not any(
            link.to.removeprefix("[[").removesuffix("]]") == parent for link in task.links
        ):
            errors.append(f"{name}: нет связи с родителем {parent}")

    for link in task.links:
        target = link.to.removeprefix("[[").removesuffix("]]")
        if target not in existing:
            errors.append(f"{name}: связь на несуществующую задачу {target}")
    return errors
