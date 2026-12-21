#!/usr/bin/env python3
"""Подключает ArtelFlow к Codex CLI.

  python adapters/codex/install.py <проект> [--codex-home <папка>] [--skills-dir <папка>] [--check] [--remove]

Что пишет:
  ~/.agents/skills/artelflow-<скил>/SKILL.md  скилы и субагенты из core/ (пути — абсолютные к этому ArtelFlow)
  ~/.codex/config.toml                         [mcp_servers.git-context] через uv, если его там нет
  ~/.codex/AGENTS.md                           блок core/AGENTS.md и роли ведущего между метками artelflow; остальное не трогает
  <проект>/.codex/rules/artelflow.rules        запреты из команд действий ресурсов (Codex читает их,
                                               когда проект помечен доверенным)

Codex не поддерживает импорт в AGENTS.md, поэтому блок — копия. Он лежит в
глобальном AGENTS.md машины, а не в репозитории проекта: не коммитится и действует
только в проектах с .artelflow.json. После обновления ArtelFlow запусти скрипт
снова (--check покажет, что разошлось). Блок, оставшийся в AGENTS.md проекта от
прежней версии, скрипт убирает. Ветки из команд действий защищает branch protection на
сервере. MCP-инструменты из них правилами Codex не закрываются — скрипт их
называет.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import sys
from pathlib import Path

ADAPTER = Path(__file__).resolve().parent
ROOT = ADAPTER.parents[1]
sys.path.insert(0, str(ROOT / "adapters" / "claude"))
sys.path.insert(0, str(ROOT / "core" / "checks"))

import build  # noqa: E402
from risk import guarded_rules, load_resources, workspace_dir  # noqa: E402

BEGIN = "<!-- artelflow:begin — блок генерирует adapters/codex/install.py, правь core/AGENTS.md -->"
END = "<!-- artelflow:end -->"
PREFIX = "artelflow-"
MCP_HEADER = "[mcp_servers.git-context]"


def skills() -> dict[Path, str]:
    """Скилы и субагенты Codex: имя папки → SKILL.md и файлы скила."""
    config = json.loads(build.read(build.MANIFEST))
    links = build.link_map(config)
    files: dict[Path, str] = {}
    entries = {**config.get("skills", {}), **config.get("agents", {})}
    for name, item in entries.items():
        folder = Path(PREFIX + name)
        path = build.SOURCE / item["source"]
        head, body = build.split_frontmatter(path, build.read(path))
        if "append" in item:
            body = body.rstrip() + "\n\n" + build.sections(build.read(build.SOURCE / item["append"]["source"]), item["append"]["sections"])
        body = build.rewrite_links(body, links)
        body = absolute_core(body)
        note = f"<!-- Сгенерировано из core/{item['source']} скриптом adapters/codex/install.py -->"
        files[folder / "SKILL.md"] = f"---\n{head}\n---\n{note}\n\n{body}"
    return files


def absolute_core(text: str) -> str:
    core = (ROOT / "core").as_posix()
    return re.sub(r"(?<![\w/.$])core/", core + "/", text)


MODELS = Path(__file__).resolve().parent / "models.json"  # уровень → модель Codex


def agents_block() -> str:
    text = "\n\n".join(build.read(build.SOURCE / name).rstrip() for name in build.SESSION_FILES)
    text += "\n\n" + build.models_line(json.loads(build.read(MODELS)))
    text += (" Субагентов у Codex нет: агента запускай отдельным процессом — `python <ArtelFlow>/adapters/run.py"
             " --agent <агент> --executor <id> --key <ключ>` (исполнителей даёт `context.build`).")
    text += (" Если задана переменная окружения ARTELFLOW_AGENT, тебя запустили этим процессом как агента:"
             " роль ведущего выше не твоя, работай только по файлу `core/agents/<значение>.md` и тексту запроса.")
    header = (
        "Правила ArtelFlow действуют только в проекте, где в корне репозитория есть `.artelflow.json`; "
        "в остальных проектах этот блок не применяй.\n"
        f"Папка ArtelFlow — `{ROOT.as_posix()}` (перекрывает переменная ARTELFLOW_HOME), workspace — поле "
        "`workspace` в `.artelflow.json`.\n\n"
    )
    return f"{BEGIN}\n{header}{text}\n{END}\n"


def merged_agents(current: str | None, block: str | None) -> str | None:
    if current is None:
        return block
    pattern = re.compile(re.escape(BEGIN.split(" — ")[0]) + r".*?" + re.escape(END) + r"\n?", re.DOTALL)
    if pattern.search(current):
        replacement = block or ""
        result = pattern.sub(lambda _: replacement, current, count=1)
        return result if result.strip() else None
    if block is None:
        return current
    return current.rstrip() + "\n\n" + block


def rules_file(resources: list[dict]) -> tuple[str | None, list[dict]]:
    lines, skipped = [], []
    for rule in guarded_rules(resources):
        if rule["kind"] != "command":
            skipped.append(rule)
            continue
        decision = "forbidden" if rule["verdict"] == "deny" else "prompt"
        why = "делает человек: агент готовит команду, проверку и план отката" if decision == "forbidden" else "нужно подтверждение именно этого действия"
        lines.append(
            "prefix_rule(\n"
            f"    pattern = {json.dumps(shlex.split(rule['value']), ensure_ascii=False)},\n"
            f"    decision = \"{decision}\",\n"
            f"    justification = {json.dumps('ArtelFlow, ' + rule['resource'] + ': ' + why, ensure_ascii=False)},\n"
            ")\n"
        )
    if not lines:
        return None, skipped
    head = "# Генерирует adapters/codex/install.py из команд действий ресурсов проекта. Руками не правь.\n\n"
    return head + "\n".join(lines), skipped


def mcp_block() -> str:
    args = ["run", "--quiet", "--frozen", "--directory", (ROOT / "mcp" / "git-context").as_posix(), "git-context-server"]
    return f"\n{MCP_HEADER}\ncommand = \"uv\"\nargs = {json.dumps(args)}\n"


def plan(project: Path, codex_home: Path, skills_dir: Path, remove: bool) -> dict[Path, str | None]:
    """Путь → новое содержимое (None — удалить)."""
    changes: dict[Path, str | None] = {}
    wanted = {} if remove else skills()
    for folder in skills_dir.glob(PREFIX + "*"):
        for path in folder.rglob("*"):
            if path.is_file() and path.relative_to(skills_dir) not in wanted:
                changes[path] = None
    for relative, text in wanted.items():
        changes[skills_dir / relative] = text

    agents = codex_home / "AGENTS.md"
    current = agents.read_text(encoding="utf-8") if agents.exists() else None
    changes[agents] = merged_agents(current, None if remove else agents_block())
    legacy = project / "AGENTS.md"
    if legacy.exists():
        current = legacy.read_text(encoding="utf-8")
        changes[legacy] = merged_agents(current, None)

    rules = project / ".codex" / "rules" / "artelflow.rules"
    text, _ = rules_file(load_resources(workspace_dir(project)))
    changes[rules] = None if remove else text

    config = codex_home / "config.toml"
    current = config.read_text(encoding="utf-8") if config.exists() else ""
    if not remove and MCP_HEADER not in current:
        changes[config] = current.rstrip() + "\n" + mcp_block()
    return changes


def differs(path: Path, text: str | None) -> bool:
    if text is None:
        return path.exists()
    return not path.exists() or build.read(path) != text


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    options = {"--codex-home": Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")),
               "--skills-dir": Path.home() / ".agents" / "skills"}
    flags = {"--check": False, "--remove": False}
    args = []
    iterator = iter(argv)
    for arg in iterator:
        if arg in options:
            options[arg] = Path(next(iterator))
        elif arg in flags:
            flags[arg] = True
        else:
            args.append(arg)
    if len(args) != 1:
        print(__doc__)
        return 2
    project = Path(args[0]).resolve()
    changes = {p: t for p, t in plan(project, options["--codex-home"], options["--skills-dir"], flags["--remove"]).items() if differs(p, t)}

    if flags["--check"]:
        for path in sorted(changes):
            print(f"расходится: {path}")
        print("Codex подключён и совпадает с ArtelFlow." if not changes else "Запусти без --check.")
        return 1 if changes else 0

    for path, text in changes.items():
        if text is None:
            path.unlink()
            if path.parent.name.startswith(PREFIX) and not any(path.parent.iterdir()):
                shutil.rmtree(path.parent)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    print(f"{'Отключено' if flags['--remove'] else 'Подключено'}: изменено файлов {len(changes)}")

    if not flags["--remove"]:
        _, skipped = rules_file(load_resources(workspace_dir(project)))
        for rule in skipped:
            where = "branch protection на сервере" if rule["kind"] == "branch" else "правилами Codex не закрывается — отключи инструмент или настрой подтверждение в его MCP"
            print(f"{rule['kind']} {rule['value']} ({rule['resource']}): {where}")
        if flags["--remove"] is False and MCP_HEADER in (options["--codex-home"] / "config.toml").read_text(encoding="utf-8"):
            print(f"MCP git-context — в {options['--codex-home'] / 'config.toml'}; секцию при --remove убери руками")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
