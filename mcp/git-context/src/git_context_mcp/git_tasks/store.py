from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

from ..errors import GitTaskError
from ..knowledge import KnowledgeRepo
from . import validate
from .format import (
    resource_list,
    BoardMeta,
    ContextFile,
    TaskFile,
    TaskLink,
    normalize_key,
    parent_key,
    parse_meta,
    parse_task,
    serialize_meta,
    serialize_task,
    validate_priority,
)
from .ids import make_child_key, make_key


META_FILENAME = "_meta.yaml"
TASKS_DIRNAME = "tasks"
BOARDS_DIRNAME = "boards"
COMMENTS_SECTION = "Комментарии"
PARENT_LINK_REASON = "шаг родителя"
CONTEXT_FILE_DIR_PREFIXES = ("domains/", "research/", "artifacts/")

# Draft body field -> canonical section header.
DRAFT_SECTION_MAP = (
    ("description", "Описание"),
    ("context", "Контекст"),
    ("expected_result", "Ожидаемый результат"),
    ("acceptance_criteria", "Критерии приёмки"),
    ("non_goals", "Вне scope"),
    ("constraints", "Ограничения"),
    ("comments", "Комментарии"),
)
# Sections whose draft value is always rendered as a markdown bullet list.
_LIST_FIELDS = {"acceptance_criteria", "non_goals", "constraints"}


class GitTaskStore:
    """File-backed task store for one board directory (boards/<BOARD>)."""

    def __init__(self, board_root: Path) -> None:
        self.board_root = Path(board_root).resolve()

    @classmethod
    def from_default_layout(
        cls,
        project_root: Path,
        board: str = "MAIN",
        repo_name: str = "workspace",
    ) -> "GitTaskStore":
        """Resolve workspace next to project_root and open boards/<board>."""
        if not isinstance(board, str) or not board.strip():
            raise GitTaskError("Board name is required.")
        repo = KnowledgeRepo.from_default_layout(project_root=project_root, repo_name=repo_name)
        board_root = (repo.repo_path / BOARDS_DIRNAME / board.strip()).resolve()
        return cls(board_root)

    @property
    def tasks_dir(self) -> Path:
        return (self.board_root / TASKS_DIRNAME).resolve()

    @property
    def knowledge_root(self) -> Path:
        return self.board_root.parent.parent.resolve()

    @property
    def meta_path(self) -> Path:
        return self.board_root / META_FILENAME

    def meta(self) -> BoardMeta:
        if not self.meta_path.exists():
            raise GitTaskError(f"Board meta not found: {self.meta_path}")
        return parse_meta(self.meta_path.read_text(encoding="utf-8"))

    def write_meta(self, meta: BoardMeta) -> None:
        self.meta_path.write_text(serialize_meta(meta), encoding="utf-8", newline="\n")

    def current_sprint(self) -> str | None:
        return self.meta().current_sprint

    def task_path(self, key: str) -> Path:
        safe_key = normalize_key(key)
        target = (self.tasks_dir / f"{safe_key}.md").resolve()
        if target.parent != self.tasks_dir:
            raise GitTaskError(f"Unsafe task path: {target}")
        return target

    def read(self, key: str) -> TaskFile:
        target = self.task_path(key)
        if not target.exists():
            raise GitTaskError(f"Task not found: {key}")
        return parse_task(target.read_text(encoding="utf-8"))

    def list(self) -> list[TaskFile]:
        if not self.tasks_dir.exists():
            return []
        tasks: list[TaskFile] = []
        for path in sorted(self.tasks_dir.glob("*.md")):
            if path.name.endswith(".context.md"):
                continue
            tasks.append(parse_task(path.read_text(encoding="utf-8")))
        return tasks

    def write(self, task: TaskFile, *, overwrite: bool = False) -> Path:
        target = self.task_path(task.key)
        if target.exists() and not overwrite:
            raise GitTaskError(f"Task already exists: {task.key}")
        self.tasks_dir.mkdir(parents=True, exist_ok=True)
        target.write_text(serialize_task(task), encoding="utf-8", newline="\n")
        return target

    def create(
        self,
        draft: dict[str, Any],
        *,
        allowed: dict[str, list[str]] | None = None,
        role_contracts: dict[str, str] | None = None,
        people: list[str] | None = None,
        resource_actions: dict[str, dict[str, str]] | None = None,
        model_tiers: list[str] | None = None,
        today: date | None = None,
    ) -> TaskFile:
        meta = self.meta()
        title = draft.get("title")
        if not isinstance(title, str) or not title.strip():
            raise GitTaskError("Draft requires a non-empty title.")

        status = draft.get("status") or "open"
        validate.validate_status(status)
        priority = validate_priority(draft.get("priority", "normal"))

        components = _str_list(draft.get("components"), "components")
        tags = _str_list(draft.get("tags"), "tags")
        if allowed is not None:
            validate.validate_unknown_values(components, tags, allowed)
        model = _opt(draft.get("model"))
        if model_tiers is not None:
            validate.validate_model(model, model_tiers)
        resources = resource_list(draft.get("resources"))
        if resource_actions is not None:
            validate.validate_resources(resources, resource_actions)

        # нет поля — текущий спринт; бэклог только явным sprint: null
        sprint = _opt(draft["sprint"]) if "sprint" in draft else meta.current_sprint
        validate.validate_sprint(sprint, meta)
        role = _opt(draft.get("role"))
        if role_contracts is not None:
            role = validate.validate_role(role, role_contracts)
        assignee = _opt(draft.get("assignee"))
        observers = _str_list(draft.get("observers"), "observers")
        if people is not None:
            validate.validate_people(assignee, observers, people)

        parent = _opt(draft.get("parent"))
        links = [TaskLink.from_dict(item) for item in (draft.get("links") or [])]
        if parent is None:
            key, next_task_number = self._allocate_task_key(meta)
        else:
            key = self._allocate_child_key(parent)
            next_task_number = None
            if not any(_link_target(link) == parent for link in links):
                links.insert(
                    0,
                    TaskLink(
                        to=f"[[{parent}]]",
                        type="relates",
                        reason=PARENT_LINK_REASON,
                        read_policy="required",
                    ),
                )
        today_str = (today or date.today()).isoformat()
        context_files = [
            ContextFile.from_dict(item) for item in (draft.get("context_files") or [])
        ]
        self._validate_context_files(context_files)

        task = TaskFile(
            key=key,
            board=meta.board,
            title=title.strip(),
            status=status,
            priority=priority,
            sprint=sprint,
            assignee=assignee,
            role=role,
            model=model,
            observers=observers,
            components=components,
            tags=tags,
            resources=resources,
            links=links,
            context_files=context_files,
            created_at=today_str,
            updated_at=today_str,
            resolution=None,
            sections=_sections_from_draft(draft),
        )
        self.write(task)
        if next_task_number is not None:
            meta.next_task_number = next_task_number
            self.write_meta(meta)
        return task

    def update(
        self,
        key: str,
        patch: dict[str, Any],
        *,
        allowed: dict[str, list[str]] | None = None,
        role_contracts: dict[str, str] | None = None,
        people: list[str] | None = None,
        resource_actions: dict[str, dict[str, str]] | None = None,
        model_tiers: list[str] | None = None,
        today: date | None = None,
    ) -> TaskFile:
        task = self.read(key)
        meta = self.meta()

        if "title" in patch:
            title = patch["title"]
            if not isinstance(title, str) or not title.strip():
                raise GitTaskError("title must be a non-empty string.")
            task.title = title.strip()

        if "status" in patch:
            _apply_status(task, patch["status"], patch.get("resolution"))

        if "priority" in patch:
            task.priority = validate_priority(patch["priority"])

        if "sprint" in patch:
            sprint = _opt(patch["sprint"])
            validate.validate_sprint(sprint, meta)
            task.sprint = sprint

        if "assignee" in patch:
            task.assignee = _opt(patch["assignee"])
        if "role" in patch:
            task.role = _opt(patch["role"])
        if "model" in patch:
            model = _opt(patch["model"])
            if model_tiers is not None:
                validate.validate_model(model, model_tiers)
            task.model = model
        if "observers" in patch:
            task.observers = _str_list(patch["observers"], "observers")
        if people is not None and ("assignee" in patch or "observers" in patch):
            validate.validate_people(task.assignee, task.observers, people)

        if "components" in patch or "tags" in patch:
            components = (
                _str_list(patch["components"], "components")
                if "components" in patch
                else task.components
            )
            tags = _str_list(patch["tags"], "tags") if "tags" in patch else task.tags
            if allowed is not None:
                validate.validate_unknown_values(components, tags, allowed)
            task.components = components
            task.tags = tags

        if "resources" in patch:
            resources = resource_list(patch["resources"])
            if resource_actions is not None:
                validate.validate_resources(resources, resource_actions)
            task.resources = resources

        if "links" in patch:
            task.links = [TaskLink.from_dict(item) for item in (patch["links"] or [])]
        if "context_files" in patch:
            context_files = [
                ContextFile.from_dict(item) for item in (patch["context_files"] or [])
            ]
            self._validate_context_files(context_files)
            task.context_files = context_files
        if "sections" in patch and isinstance(patch["sections"], dict):
            for header, body in patch["sections"].items():
                task.sections[str(header)] = "" if body is None else str(body)
        if "append_sections" in patch:
            if not isinstance(patch["append_sections"], dict):
                raise GitTaskError("append_sections must be an object: {section header: text to append}.")
            for header, body in patch["append_sections"].items():
                addition = "" if body is None else str(body).strip()
                if not addition:
                    continue
                existing = task.sections.get(str(header), "").rstrip()
                task.sections[str(header)] = f"{existing}\n\n{addition}" if existing else addition

        if role_contracts is not None:
            task.role = validate.validate_role(task.role, role_contracts)

        task.updated_at = (today or date.today()).isoformat()
        self.write(task, overwrite=True)
        return task

    def set_status(
        self,
        key: str,
        target: str,
        *,
        resolution: str | None = None,
        today: date | None = None,
    ) -> TaskFile:
        task = self.read(key)
        _apply_status(task, target, resolution)
        task.updated_at = (today or date.today()).isoformat()
        self.write(task, overwrite=True)
        return task

    def add_link(self, key: str, edge: dict[str, Any], *, today: date | None = None) -> TaskFile:
        task = self.read(key)
        task.links.append(TaskLink.from_dict(edge))
        task.updated_at = (today or date.today()).isoformat()
        self.write(task, overwrite=True)
        return task

    def add_comment(self, key: str, text: str, *, today: date | None = None) -> TaskFile:
        if not isinstance(text, str) or not text.strip():
            raise GitTaskError("Comment text must be a non-empty string.")
        task = self.read(key)
        stamp = (today or date.today()).isoformat()
        line = f"- {stamp}: {text.strip()}"
        existing = task.sections.get(COMMENTS_SECTION, "").strip("\n")
        task.sections[COMMENTS_SECTION] = f"{existing}\n{line}" if existing else line
        task.updated_at = stamp
        self.write(task, overwrite=True)
        return task

    def _allocate_task_key(self, meta: BoardMeta) -> tuple[str, int]:
        # Не меньше наибольшего номера на доске + 1: отставший счётчик (после merge или
        # ручной правки) не должен выдать номер удалённой карточки.
        number = max(meta.next_task_number or 0, self._max_numeric_task_number(meta.board) + 1)
        while True:
            key = make_key(meta.board, number)
            if not self.task_path(key).exists():
                return key, number + 1
            number += 1

    def _allocate_child_key(self, parent: str) -> str:
        """Next free <parent>.M. The parent must exist on this board and be top-level."""
        parent = normalize_key(parent)
        if parent_key(parent) is not None:
            raise GitTaskError(
                f"Third task level is not allowed: {parent} is itself a child. "
                "Levels: parent and atomic; split the step into siblings under the same parent."
            )
        if not self.task_path(parent).exists():
            raise GitTaskError(f"Parent task not found: {parent}")
        number = 1
        if self.tasks_dir.exists():
            for path in self.tasks_dir.glob(f"{parent}.*.md"):
                suffix = path.stem.removeprefix(f"{parent}.")
                if suffix.isdigit():
                    number = max(number, int(suffix) + 1)
        return make_child_key(parent, number)

    def _max_numeric_task_number(self, board: str) -> int:
        if not self.tasks_dir.exists():
            return 0
        prefix = f"{board.strip()}-"
        max_number = 0
        for path in self.tasks_dir.glob(f"{prefix}*.md"):
            suffix = path.stem.removeprefix(prefix)
            if suffix.isdigit():
                max_number = max(max_number, int(suffix))
        return max_number

    def _validate_context_files(self, context_files: list[ContextFile]) -> None:
        for entry in context_files:
            target = self._context_file_path(entry.path)
            if not target.exists() or not target.is_file():
                raise GitTaskError(
                    f"context_files path not found in workspace: {entry.path}. "
                    "Create/update reusable knowledge first or remove the reference."
                )

    def _context_file_path(self, raw_path: str) -> Path:
        if "\\" in raw_path:
            raise GitTaskError(
                f"context_files path must use '/' and be relative to workspace: {raw_path}"
            )
        if raw_path.startswith("/") or raw_path.startswith("../") or "/../" in raw_path:
            raise GitTaskError(
                f"context_files path must stay inside workspace: {raw_path}"
            )
        if ":" in raw_path.split("/", 1)[0]:
            raise GitTaskError(
                f"context_files path must be a repo-relative knowledge path, not an external URL/path: {raw_path}"
            )
        if not raw_path.startswith(CONTEXT_FILE_DIR_PREFIXES):
            allowed = ", ".join(CONTEXT_FILE_DIR_PREFIXES)
            raise GitTaskError(
                f"context_files path must point to reusable knowledge ({allowed}): {raw_path}"
            )
        target = (self.knowledge_root / raw_path).resolve()
        if not target.is_relative_to(self.knowledge_root):
            raise GitTaskError(
                f"context_files path must stay inside workspace: {raw_path}"
            )
        return target


def _link_target(link: TaskLink) -> str:
    return link.to.strip().removeprefix("[[").removesuffix("]]").strip()


def _apply_status(task: TaskFile, target: Any, resolution: Any = None) -> None:
    """Закрытие ставит исход: done по умолчанию или declined — обоснованный отказ."""
    if not isinstance(target, str):
        raise GitTaskError("status must be a string.")
    if resolution is not None and target != "closed":
        raise GitTaskError("resolution is set only when closing: target must be closed.")
    validate.validate_transition(task.status, target)
    task.status = target
    if target == "closed":
        task.resolution = validate.validate_resolution(resolution or "done")
    elif target == "open":
        task.resolution = None


def _sections_from_draft(draft: dict[str, Any]) -> dict[str, str]:
    sections: dict[str, str] = {}
    for field_name, header in DRAFT_SECTION_MAP:
        if field_name not in draft:
            continue
        value = draft[field_name]
        if field_name in _LIST_FIELDS or isinstance(value, list):
            sections[header] = _render_list(value)
        else:
            sections[header] = "" if value is None else str(value).strip()
    return sections


def _render_list(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    items = [str(item).strip() for item in value if str(item).strip()]
    return "\n".join(f"- {item}" for item in items)


def _opt(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    return str(value)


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
