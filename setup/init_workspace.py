#!/usr/bin/env python3
"""Разворачивает workspace проекта по файлу ответов установки.

  uv run --no-project <ArtelFlow>/setup/init_workspace.py --check <ответы.json>
  uv run --no-project <ArtelFlow>/setup/init_workspace.py <ответы.json>

Файл ответов пишет setup/detect.py, правит агент по ответу пользователя (INSTALL.md). --check только
проверяет ответы и печатает ошибки. Без --check, если ошибок нет:

1. копирует скелет setup/templates/workspace/. Существующие файлы не трогает, кроме
   JSON-настроек .obsidian/: их дополняет настройками шаблона. Пропущенные файлы,
   отличные от шаблона, печатает списком. Доска MAIN получает ключ из ответов,
   при облачном трекере досок нет;
2. вписывает в карту domains/project/INDEX.md язык, доску и репозитории, в команду
   domains/project/team.md — людей из ответов; остальное карта получает по ходу работы;
3. делает git init (ветка main) и подключает pre-commit с проверкой карточек;
4. кладёт .artelflow.json в папку проекта и в каждый репозиторий;
5. удаляет файл ответов.

Печатает, что сделано. Код возврата 1 — ответы с ошибками, ничего не записано.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "setup" / "templates" / "workspace"
MARKER = ".artelflow.json"
BOARD_RE = re.compile(r"^[A-Z][A-Z0-9]*$")
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")


def known_roles() -> list[str]:
    catalog = (ROOT / "core" / "catalogs" / "task-catalog.yaml").read_text(encoding="utf-8")
    return re.findall(r'- value: "([^"]+)"\n\s+contract:', catalog)


def check(answers: dict) -> list[str]:
    errors = []
    project = answers.get("project") or {}
    if not Path(project.get("path") or "").is_dir():
        errors.append("project.path: нет такой папки")
    workspace = answers.get("workspace") or ""
    if not workspace:
        errors.append("workspace: пусто")
    elif Path(workspace).resolve() == ROOT or ROOT in Path(workspace).resolve().parents:
        errors.append("workspace: не внутри ArtelFlow — данные проекта лежат отдельно")
    tasks = answers.get("tasks") or {}
    if tasks.get("where") == "git":
        if not BOARD_RE.match(tasks.get("board") or ""):
            errors.append("tasks.board: латинские заглавные и цифры, с буквы, например MAIN")
    elif tasks.get("where") == "tracker":
        if not (tasks.get("tracker") or "").strip():
            errors.append("tasks.tracker: название облачного трекера")
    else:
        errors.append("tasks.where: git или tracker")
    if not (answers.get("language") or "").strip():
        errors.append("language: пусто")
    for repo in answers.get("repos") or []:
        if not (Path(repo) / ".git").exists():
            errors.append(f"repos: {repo} — не git-репозиторий")
    team = answers.get("team") or []
    if not team:
        errors.append("team: нужен хотя бы один человек")
    roles = set(known_roles())
    seen = set()
    for index, member in enumerate(team):
        where = f"team[{index}]"
        member_id = member.get("id") or ""
        if not ID_RE.match(member_id):
            errors.append(f"{where}.id: латиница в нижнем регистре, цифры и дефис")
        elif member_id in seen:
            errors.append(f"{where}.id: {member_id} повторяется")
        seen.add(member_id)
        if not (member.get("display_name") or "").strip():
            errors.append(f"{where}.display_name: пусто")
        unknown = [r for r in member.get("roles") or [] if r not in roles]
        if unknown:
            errors.append(f"{where}.roles: нет таких ролей {unknown}; есть: {', '.join(sorted(roles))}")
    return errors


def relative(path: Path, start: Path) -> str:
    try:
        return Path(os.path.relpath(path, start)).as_posix()
    except ValueError:  # другой диск в Windows
        return path.as_posix()


def merge_json(existing, template):
    """Накладывает конфиг шаблона на существующий: в список добавляет недостающие
    элементы, в словарь — ключи шаблона; остальные значения пользователя остаются."""
    if isinstance(existing, list) and isinstance(template, list):
        return existing + [item for item in template if item not in existing]
    if isinstance(existing, dict) and isinstance(template, dict):
        merged = dict(existing)
        for key, value in template.items():
            merged[key] = merge_json(existing[key], value) if key in existing else value
        return merged
    return template


def merge_obsidian(source: Path, destination: Path) -> str:
    """Существующий JSON-конфиг Obsidian получает настройки шаблона: без сниппета,
    плагина и JavaScript в Dataview доска не раскрывается.
    Возвращает merged — файл дополнен, same — уже всё есть, invalid — не JSON, не тронут."""
    try:
        existing = json.loads(destination.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return "invalid"
    merged = merge_json(existing, json.loads(source.read_text(encoding="utf-8")))
    if merged == existing:
        return "same"
    destination.write_text(json.dumps(merged, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return "merged"


def deploy(target: Path, board: str | None) -> tuple[list[str], list[str], list[str]]:
    """Копирует скелет. Возвращает созданные, дополненные и пропущенные файлы:
    пропущенный уже есть в workspace и отличается от шаблона."""
    created, merged, skipped = [], [], []
    for source in sorted(TEMPLATE.rglob("*")):
        if not source.is_file():
            continue
        parts = source.relative_to(TEMPLATE).parts
        if parts[0] == "boards":
            if board is None:
                continue
            parts = ("boards", board, *parts[2:])
        destination = target.joinpath(*parts)
        if destination.exists():
            name = "/".join(parts)
            settings = parts[0] == ".obsidian" and (len(parts) == 2 or parts[-1] == "data.json") and source.suffix == ".json"
            plugin_code = parts[:2] == (".obsidian", "plugins") and not settings
            result = merge_obsidian(source, destination) if settings else None
            if plugin_code:  # плагин мог обновиться из каталога Obsidian: его файлы не трогаем и не перечисляем
                continue
            if result == "merged":
                merged.append(name)
            elif result == "invalid" or (result is None and destination.read_bytes() != source.read_bytes()):
                skipped.append(name)
            continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        data = source.read_bytes()
        if parts[-1] == "_meta.yaml":
            data = data.replace(b"board: MAIN", f"board: {board}".encode())
        destination.write_bytes(data)
        created.append("/".join(parts))
    return created, merged, skipped


def bullet_list(items: list[str], empty: str) -> str:
    return "\n".join(f"- {item}" for item in items) if items else empty


def git_out(repo: str, *args: str) -> str | None:
    out = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, encoding="utf-8")
    return out.stdout.strip() if out.returncode == 0 else None


def fill_map(target: Path, answers: dict) -> str:
    path = target / "domains" / "project" / "INDEX.md"
    text = path.read_text(encoding="utf-8")
    if "{{language}}" not in text:
        return "карта domains/project/INDEX.md уже заполнена, не тронута"
    tasks = answers["tasks"]
    if tasks["where"] == "git":
        tasks_line = f"доска `{tasks['board']}` в workspace (`boards/{tasks['board']}/`), MCP git-context"
    else:
        tasks_line = f"{tasks['tracker']}, MCP {tasks.get('mcp') or 'по mcp/README.md ArtelFlow'}"
    repos = []
    for repo in answers.get("repos") or []:
        line = f"`{Path(repo).name}`"
        remote = git_out(repo, "remote", "get-url", "origin")
        line += f" — {remote}, `{repo}`" if remote else f" — `{repo}`"
        repos.append(line)
    values = {
        "language": answers["language"].strip(),
        "tasks": tasks_line,
        "repos": bullet_list(repos, "Кода пока нет."),
    }
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", value)
    path.write_text(text, encoding="utf-8", newline="\n")
    return "карта domains/project/INDEX.md заполнена"


def fill_team(target: Path, team: list[dict]) -> list[str]:
    path = target / "domains" / "project" / "team.md"
    text = path.read_text(encoding="utf-8")
    added = []
    for member in team:
        if re.search(rf"^id:\s*{re.escape(member['id'])}\s*$", text, re.MULTILINE):
            continue
        roles = "".join(f"\n  - {r}" for r in member.get("roles") or [])
        text += (f"\n## {member['display_name']}\n\n```yaml\nid: {member['id']}\n"
                 f"display_name: {member['display_name']}\nroles:{roles or ' []'}\n```\n")
        if (member.get("zones") or "").strip():
            text += f"\nЗоны: {member['zones'].strip()}\n"
        added.append(member["id"])
    path.write_text(text, encoding="utf-8", newline="\n")
    return added


def write_marker(folder: Path, workspace: Path) -> str:
    marker = folder / MARKER
    data = json.loads(marker.read_text(encoding="utf-8")) if marker.exists() else {}
    data.setdefault("workspace", relative(workspace, folder))
    data.setdefault("artelflow", relative(ROOT, folder))
    marker.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return f"{marker.as_posix()}: workspace {data['workspace']}, artelflow {data['artelflow']}"


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    only_check = "--check" in argv
    args = [a for a in argv if a != "--check"]
    if len(args) != 1:
        print(__doc__)
        return 2
    answers_path = Path(args[0]).resolve()
    answers = json.loads(answers_path.read_text(encoding="utf-8"))
    errors = check(answers)
    if errors:
        print("Ответы с ошибками, ничего не записано:")
        for error in errors:
            print(f"- {error}")
        return 1
    if only_check:
        print("Ответы в порядке.")
        return 0

    target = Path(answers["workspace"]).resolve()
    target.mkdir(parents=True, exist_ok=True)
    board = answers["tasks"]["board"] if answers["tasks"]["where"] == "git" else None
    created, merged, skipped = deploy(target, board)
    print(f"workspace {target.as_posix()}: создано файлов {len(created)}")
    if merged:
        print(f"дополнены настройки Obsidian: {', '.join(merged)}")
    if skipped:
        print("уже были и отличаются от шаблона, не тронуты — сверь, если доска или проверки"
              f" работают не так: {', '.join(skipped)}")
    print(fill_map(target, answers))
    added = fill_team(target, answers["team"])
    print(f"команда domains/project/team.md: добавлены {', '.join(added) or 'никто, все уже были'}")

    if subprocess.run(["git", "-C", str(target), "rev-parse", "--git-dir"], capture_output=True).returncode:
        subprocess.run(["git", "-C", str(target), "init", "-q", "-b", "main"], check=True)
        print("git init: ветка main")
    hook = subprocess.run([sys.executable, str(ROOT / "adapters" / "git" / "install.py"), str(target)],
                          capture_output=True, text=True, encoding="utf-8")
    print(hook.stdout.strip() or hook.stderr.strip())

    folders = [Path(answers["project"]["path"]).resolve(), *(Path(r).resolve() for r in answers.get("repos") or [])]
    for folder in dict.fromkeys(folders):
        print(write_marker(folder, target))

    answers_path.unlink()
    print(f"файл ответов {answers_path.as_posix()} удалён")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
