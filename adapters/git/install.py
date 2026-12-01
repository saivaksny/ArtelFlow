#!/usr/bin/env python3
"""Подключает git-хуки ArtelFlow к репозиториям через core.hooksPath.

  python adapters/git/install.py <репозиторий> [<репозиторий> ...]
  python adapters/git/install.py --remove <репозиторий> ...

core.hooksPath заменяет папку .git/hooks репозитория: если там уже были свои хуки,
установщик называет их и ничего не меняет — объедини хуки вручную.
"""
import subprocess
import sys
from pathlib import Path

HOOKS = Path(__file__).resolve().parent / "hooks"


def git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8")


def own_hooks(repo: Path) -> list[str]:
    folder = Path(git(repo, "rev-parse", "--git-path", "hooks").stdout.strip())
    if not folder.is_absolute():
        folder = repo / folder
    return sorted(p.name for p in folder.glob("*") if p.is_file() and not p.name.endswith(".sample"))


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    remove = "--remove" in argv
    repos = [Path(a).resolve() for a in argv if a != "--remove"]
    if not repos:
        print(__doc__)
        return 2
    code = 0
    for repo in repos:
        if git(repo, "rev-parse", "--git-dir").returncode:
            print(f"{repo}: не git-репозиторий")
            code = 1
            continue
        if remove:
            git(repo, "config", "--unset", "core.hooksPath")
            print(f"{repo}: хуки ArtelFlow отключены")
            continue
        existing = own_hooks(repo)
        if existing:
            print(f"{repo}: свои хуки {', '.join(existing)} — объедини с ArtelFlow вручную, ничего не менял")
            code = 1
            continue
        git(repo, "config", "core.hooksPath", HOOKS.as_posix())
        print(f"{repo}: хуки ArtelFlow подключены ({HOOKS.as_posix()})")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
