#!/usr/bin/env python3
"""Собирает плагин Claude Code из core/ по adapters/claude/manifest.json.

  python adapters/claude/build.py          пересобрать adapters/claude/plugin/
  python adapters/claude/build.py --check  сверить сборку с источником

Источник правится в core/, сборка генерируется. Ссылка на файл, который
есть в manifest.json, становится именем скила или субагента; остальные пути остаются
как есть и работают из репозитория.
"""
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "core"
MANIFEST = Path(__file__).resolve().parent / "manifest.json"
MODELS = SOURCE / "catalogs" / "models.json"  # уровни ролей и агентов; модели уровней — в адаптере
PLUGIN = ROOT / "adapters" / "claude" / "plugin"
MARKET = ROOT / ".claude-plugin" / "marketplace.json"
AGENTS_LIMIT = 10000  # additionalContext хука SessionStart
SESSION_FILES = ("AGENTS.md", "roles/lead-agent.md")  # что хук подаёт в каждую сессию


def read(path):
    return path.read_text(encoding="utf-8").replace("\r\n", "\n")


def split_frontmatter(path, text):
    match = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not match or not re.search(r"^name: ", match[1], re.M) or not re.search(r"^description: ", match[1], re.M):
        sys.exit(f"{path}: нужен frontmatter с name и description")
    return match[1], text[match.end():].lstrip("\n")


def render_extra(extra):
    return "".join(f"\n{key}: {str(value).lower() if isinstance(value, bool) else value}" for key, value in extra.items())


def link_map(config):
    """Путь источника без .md → как на него сослаться в сборке."""
    links = {}
    for name, item in config.get("skills", {}).items():
        links[item["source"].removesuffix(".md")] = f"`{name}`"
    for name, item in config.get("agents", {}).items():
        links[item["source"].removesuffix(".md")] = f"субагент `{name}`"
    return links


def rewrite_links(text, links, replace=None):
    for old, new in (replace or {}).items():
        text = text.replace(old, new)
    for target, label in links.items():
        full = re.escape(target)
        text = re.sub(rf"`?\[\[core/{full}(?:\|[^\]]*)?\]\]`?", label, text)
        text = re.sub(rf"`(?:core/|\.\./){full}\.md`", label, text)
        if target.startswith("workflows/"):
            text = text.replace(f"`{target.split('/')[1]}.md`", label)
    return text


def sections(text, names):
    """Разделы ## с заданными заголовками, в порядке names."""
    parts = {part.split("\n", 1)[0]: part for part in re.split(r"^## ", text, flags=re.M)[1:]}
    return "".join(f"## {parts[name].rstrip()}\n\n" for name in names)


def render(key, item, links, replace):
    path = SOURCE / item["source"]
    head, body = split_frontmatter(path, read(path))
    if "append" in item:
        body = body.rstrip() + "\n\n" + sections(read(SOURCE / item["append"]["source"]), item["append"]["sections"])
    folder = Path(item["source"]).parent.as_posix()
    body = re.sub(r"\]\(([\w-]+\.md)\)", rf"](core/{folder}/\1)", body)
    for extra in item.get("files", []):
        body = body.replace(f"core/{extra}", f"${{CLAUDE_PLUGIN_ROOT}}/skills/{key}/{Path(extra).name}")
    note = f"<!-- Сгенерировано из core/{item['source']}: правь источник и запусти adapters/claude/build.py -->"
    return f"---\n{head}{render_extra(item.get('frontmatter', {}))}\n---\n{note}\n\n{rewrite_links(body, links, replace)}"


def models_line(mapping):
    """Строка начала сессии: какая модель у каждого уровня на этой платформе."""
    pairs = ", ".join(f"{tier} — {model}" for tier, model in mapping.items())
    return f"Модели уровней на этой платформе (уровни ролей и агентов — `core/catalogs/models.json`): {pairs}."


def agent_models(config):
    """Модель каждого субагента манифеста по его уровню из core/catalogs/models.json."""
    tiers = json.loads(read(MODELS))["agents"]
    mapping = config.get("models", {})
    result = {}
    for name in config.get("agents", {}):
        tier = tiers.get(name)
        if tier not in mapping:
            sys.exit(f"агент {name}: уровень {tier!r} не задан в core/catalogs/models.json или в models манифеста")
        result[name] = mapping[tier]
    return result


def build(config):
    links = link_map(config)
    replace = config.get("replace", {})
    files = {}
    plugin = dict(config["plugin"])
    files[PLUGIN / ".claude-plugin" / "plugin.json"] = json.dumps(plugin, ensure_ascii=False, indent=2) + "\n"
    files[MARKET] = json.dumps({
        "name": config["marketplace"],
        "owner": {"name": config["marketplace"]},
        "plugins": [{"name": plugin["name"], "source": "./adapters/claude/plugin", "description": plugin["description"]}],
    }, ensure_ascii=False, indent=2) + "\n"
    for name, item in config.get("skills", {}).items():
        folder = PLUGIN / "skills" / name
        files[folder / "SKILL.md"] = render(name, item, links, replace)
        for extra in item.get("files", []):
            files[folder / Path(extra).name] = rewrite_links(read(SOURCE / extra), links, replace)
    models = agent_models(config)
    for name, item in config.get("agents", {}).items():
        item = {**item, "frontmatter": {**item.get("frontmatter", {}), "model": models[name]}}
        files[PLUGIN / "agents" / f"{name}.md"] = render(name, item, links, replace)
    if "models" in config:
        files[PLUGIN / "core" / "catalogs" / "platform-models.json"] = json.dumps(config["models"], ensure_ascii=False, indent=2) + "\n"
    hooks = {}
    for event, entries in config.get("hooks", {}).items():
        hooks[event] = []
        for entry in entries:
            script = entry.get("as", entry["script"])
            files[PLUGIN / script] = read(ROOT / entry["script"])
            for shared in entry.get("with", []):
                files[PLUGIN / "checks" / Path(shared).name] = read(ROOT / shared)
            # uv вместо python: на Linux и macOS часто есть только python3, uv обязателен и так
            command = {"type": "command", "command": "uv",
                       "args": ["run", "--quiet", "--no-project", f"${{CLAUDE_PLUGIN_ROOT}}/{script}"]}
            matcher = {"matcher": entry["matcher"]} if "matcher" in entry else {}
            hooks[event].append({**matcher, "hooks": [command]})
    if hooks:
        files[PLUGIN / "hooks" / "hooks.json"] = json.dumps({"hooks": hooks}, ensure_ascii=False, indent=2) + "\n"
    for bundle in config.get("bundle", []):
        source = ROOT / bundle["from"]
        for pattern in bundle["include"]:
            for path in sorted(source.glob(pattern)):
                if path.is_file() and "__pycache__" not in path.parts:
                    files[PLUGIN / bundle["to"] / path.relative_to(source)] = read(path)
    if "mcp" in config:
        files[PLUGIN / ".mcp.json"] = json.dumps({"mcpServers": config["mcp"]}, ensure_ascii=False, indent=2) + "\n"
    session = [files.get(PLUGIN / "core" / name) for name in SESSION_FILES]
    if all(text is not None for text in session) and "models" in config:
        session.append(models_line(config["models"]))  # хук добавляет её к роли
    if all(text is not None for text in session) and sum(map(len, session)) > AGENTS_LIMIT:
        sys.exit(f"core/AGENTS.md, роль ведущего и строка моделей: {sum(map(len, session))} символов, "
                 f"хук SessionStart передаёт не больше {AGENTS_LIMIT}")
    return files


def generated(path: Path) -> bool:
    """Следы запуска Python и uv внутри плагина: в git их нет, сборку они не меняют."""
    return any(part == "__pycache__" or part.endswith(".egg-info") or part == ".venv" for part in path.parts)


def on_disk():
    found = {p for p in PLUGIN.rglob("*") if p.is_file() and not generated(p)} if PLUGIN.exists() else set()
    return found | ({MARKET} if MARKET.exists() else set())


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    files = build(json.loads(read(MANIFEST)))
    if "--check" in argv:
        stale = sorted(str(p.relative_to(ROOT)) for p in files.keys() ^ on_disk())
        stale += sorted(str(p.relative_to(ROOT)) for p, text in files.items() if p.exists() and read(p) != text)
        for path in stale:
            print(f"расходится: {path}")
        print("Сборка совпадает с источником." if not stale else "Запусти uv run --no-project adapters/claude/build.py.")
        return 1 if stale else 0
    shutil.rmtree(PLUGIN, ignore_errors=True)
    for path, text in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    print(f"Собрано файлов: {len(files)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
