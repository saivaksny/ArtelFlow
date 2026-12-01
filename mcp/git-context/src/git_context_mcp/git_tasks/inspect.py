from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from ..errors import GitTaskError
from ..yaml_support import load_yaml
from .format import TaskFile
from .store import GitTaskStore


DESCRIPTION_SECTION = "Описание"
CONTEXT_SECTION = "Контекст"
EXPECTED_RESULT_SECTION = "Ожидаемый результат"
INSPECT_SECTIONS = (
    DESCRIPTION_SECTION,
    CONTEXT_SECTION,
    EXPECTED_RESULT_SECTION,
)
_HEADER_RE = re.compile(r"^##\s+(.+?)\s*$")


def inspect_task(
    project_root: Path,
    key: str,
    *,
    board: str = "MAIN",
    max_chars: int = 2500,
) -> dict[str, Any]:
    """Extract a compact read-only projection for linked-task triage."""
    store = GitTaskStore.from_default_layout(project_root, board=board)
    task = _read_inspect_task(store, key)
    max_section_chars = _normalize_max_chars(max_chars)

    return {
        "key": task.key,
        "title": task.title,
        "status": task.status,
        "priority": task.priority,
        "sprint": task.sprint,
        "assignee": task.assignee,
        "role": task.role,
        "components": list(task.components),
        "tags": list(task.tags),
        "created_at": task.created_at,
        "updated_at": task.updated_at,
        "sections_preview": {
            section: _truncate(task.sections.get(section, ""), max_section_chars)
            for section in INSPECT_SECTIONS
        },
        "limits": {"max_section_chars": max_section_chars},
        "warnings": [],
    }


def _read_inspect_task(store: GitTaskStore, key: str) -> TaskFile:
    path = store.task_path(key)
    if not path.exists():
        raise GitTaskError(f"Task not found: {key}")

    sections: dict[str, list[str]] = {name: [] for name in INSPECT_SECTIONS}

    with path.open("r", encoding="utf-8") as fh:
        first = fh.readline()
        if first.strip() != "---":
            raise GitTaskError("Task file must start with a YAML frontmatter block (---).")

        frontmatter_lines: list[str] = []
        for line in fh:
            if line.strip() == "---":
                break
            frontmatter_lines.append(line.rstrip("\n"))
        else:
            raise GitTaskError("Task file frontmatter is not closed with ---.")

        current_section: str | None = None
        for line in fh:
            match = _HEADER_RE.match(line)
            if match:
                header = match.group(1).strip()
                current_section = header if header in sections else None
                continue
            if current_section is not None:
                sections[current_section].append(line.rstrip("\n"))

    data = load_yaml("\n".join(frontmatter_lines)) or {}
    if not isinstance(data, dict):
        raise GitTaskError("Task frontmatter must be a mapping.")

    return TaskFile.from_frontmatter(
        data,
        {name: _section_text(lines) for name, lines in sections.items()},
    )


def _section_text(lines: list[str]) -> str:
    return "\n".join(lines).strip("\n")


def _truncate(text: str, max_chars: int) -> dict[str, Any]:
    normalized = "\n".join(_nonempty_lines(text))
    if len(normalized) <= max_chars:
        return {"text": normalized, "truncated": False}
    return {"text": normalized[: max_chars - 3].rstrip() + "...", "truncated": True}


def _nonempty_lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


def _normalize_max_chars(value: int) -> int:
    if type(value) is not int:
        raise GitTaskError("max_chars must be an integer.")
    if value < 200:
        return 200
    if value > 5000:
        return 5000
    return value
