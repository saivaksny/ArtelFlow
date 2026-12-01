"""Где MCP берёт флоу и данные.

ArtelFlow — один репозиторий команды: в `core/` лежат роли, каталоги и правила.
Данные (доски, задачи, знания) — в workspace: это сам репозиторий ArtelFlow или
отдельный репозиторий знаний, путь к которому передаётся `--workspace`.

`project_root` — папка `mcp/git-context/` внутри ArtelFlow; корень ArtelFlow — на два уровня выше.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from .errors import ConfigurationError

WORKSPACE_ENV = "ARTELFLOW_WORKSPACE"
CORE_ENV = "ARTELFLOW_CORE"


def artelflow_root(project_root: Path) -> Path:
    return project_root.resolve().parents[1]


def core_path(project_root: Path) -> Path:
    """Папка флоу: аргумент --core / ARTELFLOW_CORE, иначе `core/` этого репозитория ArtelFlow."""
    env_value = os.environ.get(CORE_ENV)
    if env_value:
        return Path(env_value).resolve()
    return (artelflow_root(project_root) / "core").resolve()


MARKER = ".artelflow.json"
PROJECT_ENVS = ("ARTELFLOW_PROJECT", "CLAUDE_PROJECT_DIR")


def workspace_path(project_root: Path, repo_name: str | None = None) -> Path:
    """Данные команды, по порядку:

    1. аргумент --workspace / ARTELFLOW_WORKSPACE;
    2. указатель `.artelflow.json` с полем `workspace` (путь от папки указателя) —
       ищется от папки проекта вверх, как `.git`; папка проекта — ARTELFLOW_PROJECT,
       CLAUDE_PROJECT_DIR или текущая;
    3. сам репозиторий ArtelFlow.

    Указатель лежит в корне кодового репозитория и позволяет одному ArtelFlow на
    машине обслуживать несколько проектов. `repo_name` на путь не влияет.
    """
    env_value = os.environ.get(WORKSPACE_ENV)
    if env_value:
        return Path(env_value).resolve()
    marked = workspace_from_marker(project_dir())
    if marked is not None:
        return marked
    return artelflow_root(project_root)


def project_dir() -> Path:
    for name in PROJECT_ENVS:
        value = os.environ.get(name)
        if value:
            return Path(value).resolve()
    return Path.cwd().resolve()


def workspace_from_marker(start: Path) -> Path | None:
    for folder in (start, *start.parents):
        marker = folder / MARKER
        if marker.is_file():
            try:
                data = json.loads(marker.read_text(encoding="utf-8"))
            except ValueError as error:
                raise ConfigurationError(f"{marker}: не JSON ({error})") from error
            value = data.get("workspace") if isinstance(data, dict) else None
            if not value:
                raise ConfigurationError(f"{marker}: нужно поле workspace")
            return (folder / value).resolve()
    return None


def default_project_root() -> Path:
    env_value = os.environ.get("GIT_CONTEXT_MCP_PROJECT_ROOT")
    if env_value:
        return Path(env_value).resolve()

    cwd = Path.cwd().resolve()
    if (cwd / "pyproject.toml").exists() and (cwd / "src" / "git_context_mcp").exists():
        return cwd

    package_root = Path(__file__).resolve().parents[2]
    if (package_root / "pyproject.toml").exists():
        return package_root

    raise ConfigurationError(
        "Cannot determine project root. Set GIT_CONTEXT_MCP_PROJECT_ROOT "
        "or run the server from the git-context repository root."
    )
