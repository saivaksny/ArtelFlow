from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .store import GitTaskStore


BACKLOG_KEY = "__backlog__"


def build_index(store: GitTaskStore) -> dict[str, Any]:
    """Build a derived index over all tasks of a board.

    The result is a cache (regenerated, not committed): grouping by status, sprint,
    component and tag, plus the link adjacency derived from each task's links.
    """
    tasks = store.list()

    by_status: dict[str, list[str]] = defaultdict(list)
    by_sprint: dict[str, list[str]] = defaultdict(list)
    by_component: dict[str, list[str]] = defaultdict(list)
    by_tag: dict[str, list[str]] = defaultdict(list)
    adjacency: dict[str, list[dict[str, str]]] = {}
    summary: dict[str, dict[str, Any]] = {}

    for task in tasks:
        by_status[task.status].append(task.key)
        by_sprint[task.sprint or BACKLOG_KEY].append(task.key)
        for component in task.components:
            by_component[component].append(task.key)
        for tag in task.tags:
            by_tag[tag].append(task.key)
        adjacency[task.key] = [
            {"to": _strip_wikilink(link.to), "type": link.type} for link in task.links
        ]
        summary[task.key] = {
            "title": task.title,
            "status": task.status,
            "priority": task.priority,
            "sprint": task.sprint,
            "components": list(task.components),
            "tags": list(task.tags),
        }

    try:
        board = store.meta().board
    except Exception:  # index must build even if _meta.yaml is absent/broken
        board = None

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "board": board,
        "count": len(tasks),
        "by_status": dict(by_status),
        "by_sprint": dict(by_sprint),
        "by_component": dict(by_component),
        "by_tag": dict(by_tag),
        "adjacency": adjacency,
        "tasks": summary,
    }


def write_index(store: GitTaskStore, index_path: Path) -> Path:
    index = build_index(store)
    target = Path(index_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
    return target


def _strip_wikilink(value: str) -> str:
    stripped = value.strip()
    if stripped.startswith("[[") and stripped.endswith("]]"):
        return stripped[2:-2].strip()
    return stripped
