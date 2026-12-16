from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from ..errors import GitTaskError
from ..yaml_support import dump_yaml, load_yaml


# Key = <BOARD>-<suffix>. New tasks use digits; ULID suffixes are accepted for legacy tasks.
# Child (step of a parent task) key = <BOARD>-<N>.<M>: two levels only, the third is rejected.
KEY_RE = re.compile(r"^[A-Za-z][A-Za-z0-9]*-(?:[0-9]+\.[0-9]+|[0-9A-Za-z]+)$")

DEFAULT_STATUSES = ("open", "in_progress", "need_info", "closed")
DEFAULT_PRIORITIES = ("low", "normal", "high")
# Исход закрытой задачи. fixed — прежнее значение, читается как done.
RESOLUTIONS = ("done", "declined")

# Machine body sections: rendered from task attributes, not stored in task.sections.
LINKS_SECTION = "Связи"
CONTEXT_FILES_SECTION = "Контекстные файлы"

# Canonical human-readable body sections, in render order.
SECTION_ORDER = (
    "Описание",
    "Контекст",
    "Ожидаемый результат",
    "Критерии приёмки",
    "Вне scope",
    "Ограничения",
    "Итог",
    "Комментарии",
)

# Canonical frontmatter key order (links/context_files live in body sections).
FRONTMATTER_ORDER = (
    "key",
    "board",
    "title",
    "status",
    "priority",
    "sprint",
    "assignee",
    "role",
    "model",
    "observers",
    "components",
    "tags",
    "resources",
    "created_at",
    "updated_at",
    "resolution",
)

# Links body line: - [[TARGET]] type [— reason] [(read: policy)]
# Relation types of several words ("depends on", "is dependent by") are listed
# explicitly: a one-token pattern dropped them on read, and the next write of the
# card removed the link from the file.
_LINK_LINE_RE = re.compile(
    r"^\s*-\s+\[\[(.+?)\]\]\s+(depends on|is dependent by|relates|duplicates|\S+)"
    r"(?:\s+—\s+(.+?))?(?:\s+\(read:\s*([a-z_]+)\))?\s*$"
)
READ_POLICIES = ("required", "optional", "not_needed")
# Context-files body line: - [[path]] [— reason]
_CTXFILE_LINE_RE = re.compile(r"^\s*-\s+\[\[(.+?)\]\](?:\s+—\s+(.+?))?\s*$")


def normalize_key(key: Any) -> str:
    if not isinstance(key, str):
        raise GitTaskError("Task key must be a string.")
    normalized = key.strip()
    if not KEY_RE.fullmatch(normalized):
        raise GitTaskError(
            f"Unsafe task key: {key!r}. Expected <BOARD>-<suffix>, "
            "for example MAIN-01J9X8ZK7QF, MAIN-45 or the child key MAIN-45.2 "
            "(task levels: parent and atomic only)."
        )
    return normalized


def parent_key(key: str) -> str | None:
    """Key of the parent for a child key <BOARD>-<N>.<M>; None for a top-level key."""
    normalized = normalize_key(key)
    return normalized.rsplit(".", 1)[0] if "." in normalized else None


def validate_priority(priority: Any) -> str:
    if not isinstance(priority, str) or priority not in DEFAULT_PRIORITIES:
        raise GitTaskError(
            f"Unknown priority: {priority!r}. Allowed: {', '.join(DEFAULT_PRIORITIES)}."
        )
    return priority


@dataclass
class TaskLink:
    to: str
    type: str
    reason: str | None = None
    read_policy: str | None = None

    @classmethod
    def from_dict(cls, data: Any) -> "TaskLink":
        if not isinstance(data, dict):
            raise GitTaskError("Each links entry must be a mapping.")
        to = data.get("to")
        relation = data.get("type")
        if not isinstance(to, str) or not to.strip():
            raise GitTaskError("links[].to must be a non-empty string.")
        if not isinstance(relation, str) or not relation.strip():
            raise GitTaskError("links[].type must be a non-empty string.")
        read_policy = _optional_str(data.get("read_policy"))
        if read_policy is not None and read_policy not in READ_POLICIES:
            raise GitTaskError(
                f"links[].read_policy must be one of: {', '.join(READ_POLICIES)}."
            )
        return cls(
            to=to.strip(),
            type=relation.strip(),
            reason=_optional_str(data.get("reason")),
            read_policy=read_policy,
        )

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {"to": self.to, "type": self.type}
        if self.reason is not None:
            data["reason"] = self.reason
        if self.read_policy is not None:
            data["read_policy"] = self.read_policy
        return data


@dataclass
class ContextFile:
    path: str
    reason: str | None = None

    @classmethod
    def from_dict(cls, data: Any) -> "ContextFile":
        if not isinstance(data, dict):
            raise GitTaskError("Each context_files entry must be a mapping.")
        path = data.get("path")
        if not isinstance(path, str) or not path.strip():
            raise GitTaskError("context_files[].path must be a non-empty string.")
        return cls(path=path.strip(), reason=_optional_str(data.get("reason")))

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {"path": self.path}
        if self.reason is not None:
            data["reason"] = self.reason
        return data


@dataclass
class TaskFile:
    key: str
    board: str
    title: str
    status: str = "open"
    priority: str = "normal"
    sprint: str | None = None
    assignee: str | None = None
    role: str | None = None
    model: str | None = None
    observers: list[str] = field(default_factory=list)
    components: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    resources: list[str] = field(default_factory=list)
    links: list[TaskLink] = field(default_factory=list)
    context_files: list[ContextFile] = field(default_factory=list)
    created_at: str | None = None
    updated_at: str | None = None
    resolution: str | None = None
    sections: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_frontmatter(cls, data: dict[str, Any], sections: dict[str, str]) -> "TaskFile":
        _reject_legacy_body_fields_in_frontmatter(data)
        board = data.get("board")
        title = data.get("title")
        if not isinstance(board, str) or not board.strip():
            raise GitTaskError("Task frontmatter requires a non-empty board.")
        if not isinstance(title, str) or not title.strip():
            raise GitTaskError("Task frontmatter requires a non-empty title.")
        return cls(
            key=normalize_key(data.get("key")),
            board=board.strip(),
            title=title.strip(),
            status=_str_or(data.get("status"), "open"),
            priority=validate_priority(data.get("priority", "normal")),
            sprint=_optional_str(data.get("sprint")),
            assignee=_optional_str(data.get("assignee")),
            role=_optional_str(data.get("role")),
            model=_optional_str(data.get("model")),
            observers=_str_list(data.get("observers"), "observers"),
            components=_str_list(data.get("components"), "components"),
            tags=_str_list(data.get("tags"), "tags"),
            resources=resource_list(data.get("resources")),
            links=[],
            context_files=[],
            created_at=_optional_str(data.get("created_at")),
            updated_at=_optional_str(data.get("updated_at")),
            resolution=_optional_str(data.get("resolution")),
            sections=dict(sections),
        )

    def to_frontmatter_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "board": self.board,
            "title": self.title,
            "status": self.status,
            "priority": self.priority,
            "sprint": self.sprint,
            "assignee": self.assignee,
            "role": self.role,
            "model": self.model,
            "observers": list(self.observers),
            "components": list(self.components),
            "tags": list(self.tags),
            "resources": list(self.resources),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "resolution": self.resolution,
        }


@dataclass
class BoardMeta:
    board: str
    current_sprint: str | None = None
    next_task_number: int | None = None
    sprints: list[dict[str, Any]] = field(default_factory=list)
    statuses: list[str] = field(default_factory=lambda: list(DEFAULT_STATUSES))

    def sprint_names(self) -> list[str]:
        names: list[str] = []
        for sprint in self.sprints:
            if isinstance(sprint, dict) and isinstance(sprint.get("name"), str):
                names.append(sprint["name"])
        return names


def parse_task(text: str) -> TaskFile:
    frontmatter_text, body = _split_frontmatter(text)
    data = load_yaml(frontmatter_text) or {}
    if not isinstance(data, dict):
        raise GitTaskError("Task frontmatter must be a mapping.")
    all_sections = _parse_sections(body)
    links_text = all_sections.pop(LINKS_SECTION, "")
    ctxfiles_text = all_sections.pop(CONTEXT_FILES_SECTION, "")
    task = TaskFile.from_frontmatter(data, all_sections)
    task.links = _parse_links_section(links_text)
    task.context_files = _parse_context_files_section(ctxfiles_text)
    return task


def serialize_task(task: TaskFile) -> str:
    data = task.to_frontmatter_dict()
    if not data["resources"]:
        # Поле появилось позже остальных: пустое не пишем, чтобы старые карточки не менялись.
        del data["resources"]
    if not data["model"]:
        # Необязательное поле: без него карточка остаётся как была.
        del data["model"]
    frontmatter = dump_yaml(data).strip("\n")
    parts = ["---", frontmatter, "---", ""]
    # Machine sections: written only when non-empty, before human sections.
    if task.links:
        parts.append(f"## {LINKS_SECTION}")
        parts.append("")
        parts.append(_serialize_links(task.links))
        parts.append("")
    if task.context_files:
        parts.append(f"## {CONTEXT_FILES_SECTION}")
        parts.append("")
        parts.append(_serialize_context_files(task.context_files))
        parts.append("")
    # Human sections: always write header (even empty) for stable format.
    for header in _ordered_section_names(task.sections):
        parts.append(f"## {header}")
        parts.append("")
        body = task.sections.get(header, "").strip("\n")
        if body:
            parts.append(body)
            parts.append("")
    return "\n".join(parts).rstrip("\n") + "\n"


def parse_meta(text: str) -> BoardMeta:
    data = load_yaml(text) or {}
    if not isinstance(data, dict):
        raise GitTaskError("Board _meta.yaml must be a mapping.")
    board = data.get("board")
    if not isinstance(board, str) or not board.strip():
        raise GitTaskError("_meta.yaml requires a non-empty board.")
    sprints = data.get("sprints") or []
    if not isinstance(sprints, list):
        raise GitTaskError("_meta.yaml sprints must be a list.")
    statuses_raw = data.get("statuses")
    if statuses_raw is None:
        statuses = list(DEFAULT_STATUSES)
    elif isinstance(statuses_raw, list):
        statuses = [str(item) for item in statuses_raw]
    else:
        raise GitTaskError("_meta.yaml statuses must be a list.")
    next_task_number = data.get("next_task_number")
    if next_task_number is not None:
        if type(next_task_number) is not int or next_task_number < 1:
            raise GitTaskError("_meta.yaml next_task_number must be a positive integer.")
    return BoardMeta(
        board=board.strip(),
        current_sprint=_optional_str(data.get("current_sprint")),
        next_task_number=next_task_number,
        sprints=sprints,
        statuses=statuses,
    )


def serialize_meta(meta: BoardMeta) -> str:
    data: dict[str, Any] = {
        "board": meta.board,
        "current_sprint": meta.current_sprint,
    }
    if meta.next_task_number is not None:
        data["next_task_number"] = meta.next_task_number
    data["sprints"] = meta.sprints
    data["statuses"] = list(meta.statuses)
    return dump_yaml(data)


def _ordered_section_names(sections: dict[str, str]) -> list[str]:
    ordered = list(SECTION_ORDER)
    for name in sections:
        if name not in ordered:
            ordered.append(name)
    return ordered


def _split_frontmatter(text: str) -> tuple[str, str]:
    if not text.startswith("---"):
        raise GitTaskError("Task file must start with a YAML frontmatter block (---).")
    rest = text[3:]
    if rest.startswith("\n"):
        rest = rest[1:]
    end = rest.find("\n---")
    if end == -1:
        raise GitTaskError("Task file frontmatter is not closed with ---.")
    frontmatter_text = rest[:end]
    tail = rest[end + 1 :]  # starts with the closing --- line
    newline = tail.find("\n")
    body = tail[newline + 1 :] if newline != -1 else ""
    return frontmatter_text, body


_HEADER_RE = re.compile(r"^##\s+(.+?)\s*$")


def _parse_sections(body: str) -> dict[str, str]:
    sections: dict[str, str] = {}
    current: str | None = None
    buffer: list[str] = []
    for line in body.splitlines():
        match = _HEADER_RE.match(line)
        if match:
            if current is not None:
                sections[current] = "\n".join(buffer).strip("\n")
            current = match.group(1).strip()
            buffer = []
        elif current is not None:
            buffer.append(line)
    if current is not None:
        sections[current] = "\n".join(buffer).strip("\n")
    return sections


def _parse_links_section(text: str) -> list["TaskLink"]:
    links: list[TaskLink] = []
    for line in text.splitlines():
        m = _LINK_LINE_RE.match(line)
        if m:
            links.append(
                TaskLink(
                    to=f"[[{m.group(1)}]]",
                    type=m.group(2),
                    reason=m.group(3) or None,
                    read_policy=m.group(4) or None,
                )
            )
    return links


def _parse_context_files_section(text: str) -> list["ContextFile"]:
    files: list[ContextFile] = []
    for line in text.splitlines():
        m = _CTXFILE_LINE_RE.match(line)
        if m:
            files.append(ContextFile(path=m.group(1), reason=m.group(2) or None))
    return files


def _serialize_links(links: list["TaskLink"]) -> str:
    lines: list[str] = []
    for link in links:
        target = link.to
        if not (target.startswith("[[") and target.endswith("]]")):
            target = f"[[{target}]]"
        line = f"- {target} {link.type}"
        if link.reason:
            line += f" — {link.reason}"
        if link.read_policy:
            line += f" (read: {link.read_policy})"
        lines.append(line)
    return "\n".join(lines)


def _serialize_context_files(files: list["ContextFile"]) -> str:
    lines: list[str] = []
    for f in files:
        if f.reason:
            lines.append(f"- [[{f.path}]] — {f.reason}")
        else:
            lines.append(f"- [[{f.path}]]")
    return "\n".join(lines)


def _optional_str(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    return str(value)


def _reject_legacy_body_fields_in_frontmatter(data: dict[str, Any]) -> None:
    legacy_fields = [field for field in ("links", "context_files") if field in data]
    if not legacy_fields:
        return
    raise GitTaskError(
        "links/context_files must be stored in body sections, not frontmatter: "
        + ", ".join(legacy_fields)
        + ". Use ## Связи and ## Контекстные файлы."
    )


def _str_or(value: Any, default: str) -> str:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return default


def _str_list(raw: Any, field_name: str) -> list[str]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise GitTaskError(f"{field_name} must be a list.")
    values: list[str] = []
    for index, item in enumerate(raw):
        if not isinstance(item, str) or not item.strip():
            raise GitTaskError(f"{field_name}[{index}] must be a non-empty string.")
        values.append(item.strip())
    return values


def resource_list(raw: Any) -> list[str]:
    """Ссылки «<ресурс>: <действие>». YAML без кавычек читает такую строку как
    словарь из одной пары — её принимаем так же, как строку."""
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise GitTaskError("resources must be a list.")
    values: list[str] = []
    for index, item in enumerate(raw):
        if isinstance(item, dict) and len(item) == 1:
            name, action = next(iter(item.items()))
            item = f"{name}: {action}"
        if not isinstance(item, str) or not item.strip():
            raise GitTaskError(f"resources[{index}] must be a string «<ресурс>: <действие>».")
        values.append(item.strip())
    return values


def _list(raw: Any, field_name: str) -> list[Any]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise GitTaskError(f"{field_name} must be a list.")
    return raw
