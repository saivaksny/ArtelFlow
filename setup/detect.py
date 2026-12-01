#!/usr/bin/env python3
"""Собирает факты для установки и пишет черновик ответов.

  uv run --no-project <ArtelFlow>/setup/detect.py <папка проекта> [--repo <путь> ...]

Репозитории — папка проекта, если она git-репозиторий, иначе её подпапки первого
уровня с git. Код лежит в другом месте — передай пути через --repo, тогда берутся
только они. Ничего не меняет, кроме файла <папка проекта>/.artelflow-answers.json
(перезаписывается). Секреты не читает.

Черновик — минимум для старта: где workspace, доска, язык, репозитории и автор из
git config как первый человек команды. Остальное о проекте агент узнаёт по ходу
работы. `warnings` — что показать пользователю.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ANSWERS = ".artelflow-answers.json"
TRANSLIT = dict(zip(
    "абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
    ["a", "b", "v", "g", "d", "e", "e", "zh", "z", "i", "y", "k", "l", "m", "n", "o", "p", "r", "s",
     "t", "u", "f", "h", "ts", "ch", "sh", "sch", "", "y", "", "e", "yu", "ya"],
))


def run(*args: str, cwd: Path | None = None) -> str | None:
    try:
        out = subprocess.run(args, cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                             errors="replace", timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return out.stdout.strip() if out.returncode == 0 else None


def slug(text: str) -> str:
    text = "".join(TRANSLIT.get(ch, ch) for ch in text.lower())
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


def is_artelflow(folder: Path) -> bool:
    return (folder / "core" / "AGENTS.md").is_file() and (folder / "setup" / "detect.py").is_file()


def find_repos(project: Path) -> list[Path]:
    if (project / ".git").exists():
        return [project]
    return sorted(p for p in project.iterdir()
                  if p.is_dir() and (p / ".git").exists() and not is_artelflow(p))


def readme_language(folders: list[Path]) -> str:
    for folder in folders:
        for name in ("README.md", "README.rst", "README.txt", "README"):
            if (folder / name).is_file():
                text = (folder / name).read_text(encoding="utf-8", errors="replace")
                return "русский" if re.search(r"[а-яё]", text, re.IGNORECASE) else "English"
    return "русский"


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    args, extra = [], []
    iterator = iter(argv)
    for arg in iterator:
        if arg == "--repo":
            extra.append(Path(next(iterator, "")).resolve())
        else:
            args.append(arg)
    if len(args) != 1:
        print(__doc__)
        return 2
    project = Path(args[0]).resolve()
    if not project.is_dir():
        print(f"Нет папки {project}")
        return 2

    warnings = []
    user_name = run("git", "config", "user.name", cwd=project)
    if not user_name:
        warnings.append('В git не задано имя автора: git config --global user.name "Имя Фамилия".')
    for copy in sorted(p for p in project.iterdir() if p.is_dir() and is_artelflow(p) and p.resolve() != ROOT):
        warnings.append(f"Внутри проекта лежит копия ArtelFlow {copy.as_posix()}: установка её не использует.")
    repos = extra or find_repos(project)
    for repo in repos:
        if not (repo / ".git").exists():
            warnings.append(f"{repo.as_posix()}: не git-репозиторий, в установку не войдёт.")
    repos = [r for r in repos if (r / ".git").exists()]

    team = [{"id": slug(user_name) or "me", "display_name": user_name, "roles": []}] if user_name else []
    answers = {
        "project": {"path": project.as_posix()},
        "workspace": (project.parent / f"{project.name}-knowledge").as_posix(),
        "tasks": {"where": "git", "board": "MAIN"},
        "language": readme_language([project, *repos]),
        "repos": [r.as_posix() for r in repos],
        "team": team,
        "warnings": warnings,
    }
    out = project / ANSWERS
    out.write_text(json.dumps(answers, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"Черновик ответов: {out.as_posix()}")
    print(f"Workspace: {answers['workspace']}")
    print(f"Репозитории: {', '.join(answers['repos']) or 'нет'}")
    print(f"Команда: {user_name or 'нет — в git не задано имя'}")
    for line in warnings:
        print(f"! {line}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
