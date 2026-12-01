#!/usr/bin/env python3
"""Права Claude Code из ресурсов проекта.

  python adapters/claude/permissions.py <папка проекта> [--workspace <workspace>] [--check]

Workspace по умолчанию — из указателя .artelflow.json проекта (core/checks/risk.py).

Переводит команды действий ресурсов (core/checks/risk.py) в `permissions.ask` и
`permissions.deny` файла `<папка проекта>/.claude/settings.json`:
  команда «sudo promote»     → Bash(sudo promote:*)
  инструмент «mcp__srv__run» → mcp__srv__run
  ветка «branch:main»        → пропускается: её защищает branch protection на сервере.

Свои правила в settings.json не трогает. Какие правила поставил ArtelFlow, помнит
в `.claude/artelflow-permissions.json`, поэтому при повторном запуске убирает
правила ресурсов, которых больше нет. --check — только сверить, ничего не писать.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "core" / "checks"))

from risk import guarded_rules, load_resources, workspace_dir  # noqa: E402

LISTS = ("ask", "deny")


def claude_rule(rule: dict) -> str | None:
    if rule["kind"] == "command":
        return f"Bash({rule['value']}:*)"
    if rule["kind"] == "tool":
        return rule["value"]
    return None


def wanted(resources: list[dict]) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {name: [] for name in LISTS}
    for rule in guarded_rules(resources):
        text = claude_rule(rule)
        if text and text not in result[rule["verdict"]]:
            result[rule["verdict"]].append(text)
    return result


def apply(project: Path, resources: list[dict]) -> tuple[dict, dict[str, list[str]]]:
    """Новый settings.json и сами правила ArtelFlow."""
    settings_path = project / ".claude" / "settings.json"
    managed_path = project / ".claude" / "artelflow-permissions.json"
    settings = json.loads(settings_path.read_text(encoding="utf-8")) if settings_path.exists() else {}
    previous = json.loads(managed_path.read_text(encoding="utf-8")) if managed_path.exists() else {}
    rules = wanted(resources)

    permissions = settings.setdefault("permissions", {})
    for name in LISTS:
        ours_before = set(previous.get(name, [])) | {r for n in LISTS for r in rules[n]}
        kept = [item for item in permissions.get(name, []) if item not in ours_before]
        merged = kept + rules[name]
        if merged:
            permissions[name] = merged
        else:
            permissions.pop(name, None)
    if not permissions:
        settings.pop("permissions", None)
    return settings, rules


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    check = "--check" in argv
    argv = [a for a in argv if a != "--check"]
    workspace = None
    if "--workspace" in argv:
        index = argv.index("--workspace")
        workspace = Path(argv[index + 1]).resolve()
        argv = argv[:index] + argv[index + 2:]
    if not argv:
        print(__doc__)
        return 2
    project = Path(argv[0]).resolve()
    resources = load_resources(workspace or workspace_dir(project))
    settings, rules = apply(project, resources)

    settings_path = project / ".claude" / "settings.json"
    managed_path = project / ".claude" / "artelflow-permissions.json"
    text = json.dumps(settings, ensure_ascii=False, indent=2) + "\n"
    current = settings_path.read_text(encoding="utf-8") if settings_path.exists() else "{}\n"
    if check:
        same = json.loads(current) == settings
        print("Права совпадают с ресурсами." if same else "Права расходятся с ресурсами: запусти без --check.")
        return 0 if same else 1

    settings_path.parent.mkdir(parents=True, exist_ok=True)
    settings_path.write_text(text, encoding="utf-8", newline="\n")
    managed_path.write_text(json.dumps(rules, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    skipped = [r for r in guarded_rules(resources) if r["kind"] == "branch"]
    print(f"{settings_path}: ask {len(rules['ask'])}, deny {len(rules['deny'])}")
    for rule in skipped:
        print(f"ветка {rule['value']} ({rule['resource']}) — включи для неё branch protection на сервере")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
