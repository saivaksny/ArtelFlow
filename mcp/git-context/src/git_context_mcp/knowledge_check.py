"""Проверка знаний workspace по core/catalogs/knowledge.md.

Ошибки (блокируют коммит): ссылка из `domains/` никуда не ведёт; у ресурса неверные
действия — от них зависят права агента. Предупреждения: файл `domains/` без входящей
ссылки; папка части без компонента в `values.yaml`.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .catalog_values import load_allowed_values
from .project_map import PROJECT_MAP_PATH, load_resources

_LINK_RE = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|[^\]]*)?\]\]")
_FENCE_RE = re.compile(r"```.*?```", re.DOTALL)
_INLINE_CODE_RE = re.compile(r"`[^`\n]*`")
_SKIP_DIRS = {".git", ".obsidian", ".index", "node_modules"}
_NO_INCOMING_NEEDED = {"domains/README.md", PROJECT_MAP_PATH}


@dataclass
class KnowledgeReport:
    checked: int = 0
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _links(text: str) -> list[str]:
    """Wikilinks вне кода: в блоках кода и `…` лежат примеры, а не связи."""
    text = _INLINE_CODE_RE.sub("", _FENCE_RE.sub("", text))
    return [match.group(1).strip() for match in _LINK_RE.finditer(text)]


def check_knowledge(workspace: Path) -> KnowledgeReport:
    report = KnowledgeReport()
    notes = [p for p in workspace.rglob("*.md") if not _SKIP_DIRS.intersection(p.relative_to(workspace).parts)]
    by_path = {p.relative_to(workspace).as_posix(): p for p in notes}
    by_stem: dict[str, list[str]] = {}
    for relative in by_path:
        by_stem.setdefault(Path(relative).stem, []).append(relative)

    def resolve(target: str) -> str | None:
        target = target.removesuffix(".md")
        if "/" not in target:
            found = by_stem.get(target)
            return found[0] if found else None
        candidate = f"{target}.md"
        return candidate if candidate in by_path else None

    incoming: set[str] = set()
    for relative, path in sorted(by_path.items()):
        resolved_links = [(link, resolve(link)) for link in _links(path.read_text(encoding="utf-8"))]
        incoming.update(target for _, target in resolved_links if target and target != relative)
        if not relative.startswith("domains/"):
            continue
        report.checked += 1
        for link, target in resolved_links:
            if target is None:
                report.errors.append(f"{relative}: ссылка [[{link}]] никуда не ведёт")

    for relative in sorted(by_path):
        if relative.startswith("domains/") and relative not in incoming and relative not in _NO_INCOMING_NEEDED:
            report.warnings.append(f"{relative}: на файл никто не ссылается — сошлись из карты или узла части")

    _, resource_problems = load_resources(workspace)
    report.errors.extend(resource_problems)

    values_path = workspace / "domains" / "project" / "values.yaml"
    components = load_allowed_values(values_path)["components"] if values_path.is_file() else []
    slugs = {re.sub(r"[^a-z0-9а-яё]+", "-", c.lower()).strip("-") for c in components}
    domains = workspace / "domains"
    if domains.is_dir():
        for folder in sorted(p for p in domains.iterdir() if p.is_dir() and p.name != "project"):
            if folder.name not in slugs:
                report.warnings.append(
                    f"domains/{folder.name}/: нет компонента с таким именем в domains/project/values.yaml"
                )
    return report
