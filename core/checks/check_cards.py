"""Проверка workspace перед коммитом — для git pre-commit.

Вызывает для репозитория, в котором идёт коммит, `git-context check-cards` (изменённые
карточки досок) и `git-context check-knowledge` (ссылки и ресурсы в domains/). Репозиторий
не workspace — нет ни boards/, ни domains/ — коммит проходит. Сам git-context
запускается через uv из `mcp/git-context/` этого ArtelFlow; без uv — из его `.venv` или
PATH. Если его нет, хук предупреждает и коммит не блокирует: проверку повторит CI.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from risk import artelflow_root


def git_context_command() -> list[str] | None:
    mcp = artelflow_root() / "mcp" / "git-context"
    if shutil.which("uv"):
        return ["uv", "run", "--quiet", "--frozen", "--directory", str(mcp), "git-context"]
    venv = mcp / ".venv"
    for python in (venv / "Scripts" / "python.exe", venv / "bin" / "python"):
        if python.exists():
            return [str(python), "-m", "git_context_mcp.cli"]
    found = shutil.which("git-context")
    return [found] if found else None


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    top = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, encoding="utf-8"
    ).stdout.strip()
    checks = []
    if top and (Path(top) / "boards").is_dir():
        checks.append("check-cards")
    if top and (Path(top) / "domains").is_dir():
        checks.append("check-knowledge")
    if not checks:
        return 0
    command = git_context_command()
    if command is None:
        print("ArtelFlow: git-context не найден, workspace не проверен. Нужен uv: mcp/README.md ArtelFlow.")
        return 0
    codes = [subprocess.run([*command, check, "--workspace", top]).returncode for check in checks]
    return max(codes)


if __name__ == "__main__":
    sys.exit(main())
