from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from typing import Any

from git_context_mcp.errors import AiContextParseError
from git_context_mcp.yaml_support import dump_yaml, load_yaml


@dataclass(frozen=True)
class GitContext:
    repo: str
    ref: str
    resolved_ref: str | None
    files: list[str]


@dataclass(frozen=True)
class RelatedTaskContext:
    task_id: str
    relation: str | None
    reason: str | None
    content_hint: str | None
    read_policy: str | None


@dataclass(frozen=True)
class TaskContext:
    origin: dict[str, Any]
    related_tasks: list[RelatedTaskContext]


@dataclass(frozen=True)
class AiContext:
    version: int
    mode: str
    git_context: GitContext
    task_context: TaskContext
    notes: list[str]


@dataclass(frozen=True)
class AiContextDescriptionUpdate:
    description: str
    ai_context: dict[str, Any]
    was_present: bool
    changed: bool
    added_files: list[str]
    removed_files: list[str]
    added_notes: list[str]


@dataclass(frozen=True)
class _AiContextBlockLocation:
    start: int
    end: int
    base_indent: int


DEFAULT_AI_CONTEXT_REPO = "agent-knowledge"
DEFAULT_AI_CONTEXT_REF = "master"


def extract_ai_context_block(description: str) -> str:
    location = _find_ai_context_block(description)
    if location is None:
        raise AiContextParseError("AI_CONTEXT block not found in task description.")

    lines = description.splitlines()
    block_lines: list[str] = []
    for line in lines[location.start:location.end]:
        if len(line) >= location.base_indent:
            block_lines.append(line[location.base_indent:])
        else:
            block_lines.append(line.lstrip(" "))

    return "\n".join(block_lines).strip() + "\n"


def ai_context_mapping_from_description(description: str) -> dict[str, Any]:
    block = extract_ai_context_block(description)
    raw = load_yaml(block)

    if not isinstance(raw, dict) or "AI_CONTEXT" not in raw:
        raise AiContextParseError("AI_CONTEXT block must parse as a mapping with AI_CONTEXT root.")

    data = raw["AI_CONTEXT"]
    if not isinstance(data, dict):
        raise AiContextParseError("AI_CONTEXT value must be a mapping.")

    return data


def update_ai_context_description(description: str, patch: dict[str, Any]) -> AiContextDescriptionUpdate:
    if not isinstance(patch, dict):
        raise AiContextParseError("AI_CONTEXT patch must be a mapping.")

    try:
        current = ai_context_mapping_from_description(description)
        was_present = True
    except AiContextParseError as exc:
        if "AI_CONTEXT block not found" not in str(exc):
            raise
        current = _default_ai_context_mapping()
        was_present = False

    updated = deepcopy(current)
    operations = _normalize_ai_context_patch(patch)
    added_files = _merge_unique_strings(
        updated["git_context"],
        "files",
        operations.pop("add_files"),
    )
    removed_files = _remove_strings(
        updated["git_context"],
        "files",
        operations.pop("remove_files"),
    )
    added_notes = _merge_unique_strings(updated, "notes", operations.pop("add_notes"))

    updated = _deep_merge(updated, operations)
    _validate_ai_context_mapping(updated)

    new_description = replace_ai_context_block(description, updated)
    return AiContextDescriptionUpdate(
        description=new_description,
        ai_context=updated,
        was_present=was_present,
        changed=new_description != description,
        added_files=added_files,
        removed_files=removed_files,
        added_notes=added_notes,
    )


def replace_ai_context_block(description: str, ai_context: dict[str, Any]) -> str:
    _validate_ai_context_mapping(ai_context)

    block = dump_yaml({"AI_CONTEXT": ai_context}).strip()
    location = _find_ai_context_block(description)
    if location is None:
        if not description.strip():
            return f"{block}\n"
        return f"{description.rstrip()}\n\n{block}\n"

    lines = description.splitlines()
    new_lines = lines[:location.start] + block.splitlines() + lines[location.end:]
    return "\n".join(new_lines).rstrip() + "\n"


def _find_ai_context_block(description: str) -> _AiContextBlockLocation | None:
    lines = description.splitlines()
    start_index = None
    base_indent = 0
    for index, line in enumerate(lines):
        stripped = line.strip()
        if stripped == "AI_CONTEXT:" or stripped.startswith("AI_CONTEXT:"):
            start_index = index
            base_indent = len(line) - len(line.lstrip(" "))
            break

    if start_index is None:
        return None

    end_index = len(lines)
    for index, line in enumerate(lines[start_index + 1:], start=start_index + 1):
        if line.strip():
            indent = len(line) - len(line.lstrip(" "))
            if indent <= base_indent:
                end_index = index
                break

    return _AiContextBlockLocation(start=start_index, end=end_index, base_indent=base_indent)


def parse_ai_context(description: str) -> AiContext:
    data = ai_context_mapping_from_description(description)

    git_data = data.get("git_context")
    if not isinstance(git_data, dict):
        raise AiContextParseError("AI_CONTEXT.git_context must be a mapping.")

    files = git_data.get("files")
    if not isinstance(files, list) or not all(isinstance(item, str) for item in files):
        raise AiContextParseError("AI_CONTEXT.git_context.files must be a list of strings.")

    repo = git_data.get("repo")
    ref = git_data.get("ref")
    if not isinstance(repo, str) or not repo:
        raise AiContextParseError("AI_CONTEXT.git_context.repo must be a non-empty string.")
    if not isinstance(ref, str) or not ref:
        raise AiContextParseError("AI_CONTEXT.git_context.ref must be a non-empty string.")

    mode = data.get("mode", "active")
    if mode not in {"active", "archived"}:
        raise AiContextParseError("AI_CONTEXT.mode must be active or archived.")

    version = data.get("version", 1)
    if not isinstance(version, int):
        raise AiContextParseError("AI_CONTEXT.version must be an integer.")

    resolved_ref = git_data.get("resolved_ref")
    if resolved_ref is not None and not isinstance(resolved_ref, str):
        raise AiContextParseError("AI_CONTEXT.git_context.resolved_ref must be null or string.")

    task_context = _normalize_task_context(
        data.get("task_context"),
        legacy_origin=data.get("handoff"),
        legacy_related_tasks=data.get("task_links"),
    )

    notes = data.get("notes") or []
    if not isinstance(notes, list) or not all(isinstance(item, str) for item in notes):
        raise AiContextParseError("AI_CONTEXT.notes must be a list of strings when present.")

    return AiContext(
        version=version,
        mode=mode,
        git_context=GitContext(
            repo=repo,
            ref=ref,
            resolved_ref=resolved_ref,
            files=files,
        ),
        task_context=task_context,
        notes=notes,
    )


def _default_ai_context_mapping() -> dict[str, Any]:
    return {
        "version": 1,
        "mode": "active",
        "git_context": {
            "repo": DEFAULT_AI_CONTEXT_REPO,
            "ref": DEFAULT_AI_CONTEXT_REF,
            "resolved_ref": None,
            "files": [],
        },
        "task_context": {
            "origin": {
                "from_task": None,
                "reason": "",
                "context": [],
                "links": [],
            },
            "related_tasks": [],
        },
        "notes": [],
    }


def _normalize_ai_context_patch(patch: dict[str, Any]) -> dict[str, Any]:
    normalized = deepcopy(patch)
    git_patch = normalized.setdefault("git_context", {})
    if not isinstance(git_patch, dict):
        raise AiContextParseError("AI_CONTEXT patch git_context must be a mapping.")

    for source_key in ("repo", "ref", "resolved_ref", "files"):
        if source_key in normalized:
            git_patch[source_key] = normalized.pop(source_key)

    normalized["add_files"] = _string_list(normalized.pop("add_files", []), "add_files")
    normalized["remove_files"] = _string_list(normalized.pop("remove_files", []), "remove_files")
    normalized["add_notes"] = _string_list(normalized.pop("add_notes", []), "add_notes")

    _validate_repo_paths(normalized["add_files"], "add_files")
    _validate_repo_paths(normalized["remove_files"], "remove_files")
    if "files" in git_patch:
        files = _string_list(git_patch["files"], "git_context.files")
        _validate_repo_paths(files, "git_context.files")
        git_patch["files"] = files

    if not git_patch:
        normalized.pop("git_context", None)

    return normalized


def _validate_ai_context_mapping(data: dict[str, Any]) -> None:
    if not isinstance(data, dict):
        raise AiContextParseError("AI_CONTEXT value must be a mapping.")
    ai_context = parse_ai_context(dump_yaml({"AI_CONTEXT": data}))
    _validate_repo_paths(ai_context.git_context.files, "git_context.files")


def _deep_merge(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    result = deepcopy(base)
    for key, value in patch.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = deepcopy(value)
    return result


def _merge_unique_strings(target: dict[str, Any], key: str, values: list[str]) -> list[str]:
    if not values:
        return []

    current = target.get(key)
    if current is None:
        current = []
    if not isinstance(current, list) or not all(isinstance(item, str) for item in current):
        raise AiContextParseError(f"AI_CONTEXT.{key} must be a list of strings.")

    added: list[str] = []
    for value in values:
        if value not in current:
            current.append(value)
            added.append(value)

    target[key] = current
    return added


def _remove_strings(target: dict[str, Any], key: str, values: list[str]) -> list[str]:
    if not values:
        return []

    current = target.get(key)
    if not isinstance(current, list) or not all(isinstance(item, str) for item in current):
        raise AiContextParseError(f"AI_CONTEXT.{key} must be a list of strings.")

    removed = [value for value in values if value in current]
    target[key] = [value for value in current if value not in values]
    return removed


def _string_list(value: Any, field_name: str) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        normalized = value.strip()
        return [normalized] if normalized else []
    if not isinstance(value, list):
        raise AiContextParseError(f"{field_name} must be a list of strings.")

    result: list[str] = []
    for index, item in enumerate(value):
        if not isinstance(item, str):
            raise AiContextParseError(f"{field_name}[{index}] must be a string.")
        normalized = item.strip()
        if normalized:
            result.append(normalized)
    return result


def _normalize_task_context(
    value: Any,
    legacy_origin: Any,
    legacy_related_tasks: Any,
) -> TaskContext:
    if value is None:
        context_data: dict[str, Any] = {}
    elif isinstance(value, dict):
        context_data = value
    else:
        raise AiContextParseError("AI_CONTEXT.task_context must be a mapping when present.")

    origin = context_data.get("origin", legacy_origin or {})
    if origin is None:
        origin = {}
    if not isinstance(origin, dict):
        raise AiContextParseError("AI_CONTEXT.task_context.origin must be a mapping when present.")

    related_tasks = context_data.get("related_tasks", legacy_related_tasks or [])
    return TaskContext(
        origin=origin,
        related_tasks=_normalize_related_tasks(related_tasks, "AI_CONTEXT.task_context.related_tasks"),
    )


def _normalize_related_tasks(value: Any, field_name: str) -> list[RelatedTaskContext]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise AiContextParseError(f"{field_name} must be a list when present.")

    result: list[RelatedTaskContext] = []
    for index, item in enumerate(value):
        if not isinstance(item, dict):
            raise AiContextParseError(f"{field_name}[{index}] must be a mapping.")

        task_id = _optional_str(item.get("task_id"))
        if task_id is None:
            raise AiContextParseError(
                f"{field_name}[{index}].task_id must be a non-empty string."
            )

        read_policy = _optional_str(item.get("read_policy"))
        if read_policy is not None and read_policy not in {"required", "optional", "not_needed"}:
            raise AiContextParseError(
                f"{field_name}[{index}].read_policy must be required, optional, or not_needed."
            )

        result.append(
            RelatedTaskContext(
                task_id=task_id,
                relation=_optional_str(item.get("relation")),
                reason=_optional_str(item.get("reason")),
                content_hint=_optional_str(item.get("content_hint")),
                read_policy=read_policy,
            )
        )

    return result


def _optional_str(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise AiContextParseError(f"Expected string value, got {type(value).__name__}.")

    normalized = value.strip()
    return normalized or None


def _validate_repo_paths(paths: list[str], field_name: str) -> None:
    for path in paths:
        normalized = path.replace("\\", "/")
        if (
            not normalized
            or ":" in normalized
            or normalized.startswith("/")
            or normalized.startswith("//")
            or normalized.startswith("../")
            or "/../" in normalized
            or normalized == ".."
        ):
            raise AiContextParseError(f"Unsafe repo path in {field_name}: {path}")
