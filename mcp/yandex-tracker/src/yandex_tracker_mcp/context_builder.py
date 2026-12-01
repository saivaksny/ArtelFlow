from __future__ import annotations

from pathlib import Path
from typing import Any

from .ai_context import RelatedTaskContext, parse_ai_context
from git_context_mcp.errors import AgentContextError, AiContextParseError
from .git_knowledge import GitKnowledgeRepo, LoadedKnowledgeFile, MissingKnowledgeFile
from .client import (
    LoadedTrackerAttachment,
    SkippedTrackerAttachment,
    TrackerAdapter,
    TrackerComment,
    TrackerTask,
    tracker_adapter_from_env,
)


def build_context(
    task_id: str,
    project_root: Path,
    tracker: TrackerAdapter | None = None,
) -> dict[str, Any]:
    if tracker is None:
        tracker = tracker_adapter_from_env(project_root)

    task = tracker.get_task(task_id)
    warnings: list[str] = []
    linked_tasks_payload = _linked_tasks_payload(task_id, tracker, [], warnings)
    try:
        ai_context = parse_ai_context(task.description)
    except AiContextParseError as exc:
        if "AI_CONTEXT block not found" not in str(exc):
            raise
        warnings.append("AI_CONTEXT отсутствует, прочитана только задача Tracker.")
        return {
            "task": _task_payload(task),
            "ai_context": {
                "present": False,
                "parsed": None,
            },
            "git_files": {
                "loaded": [],
                "missing": [],
            },
            "linked_tasks": linked_tasks_payload,
            "attachments": _attachments_payload(task),
            "warnings": warnings,
        }

    linked_tasks_payload = _linked_tasks_payload(
        task_id,
        tracker,
        ai_context.task_context.related_tasks,
        warnings,
    )

    knowledge_repo = GitKnowledgeRepo.from_default_layout(
        project_root=project_root,
        repo_name=ai_context.git_context.repo,
    )

    resolved_ref = knowledge_repo.resolve_ref(
        repo=ai_context.git_context.repo,
        ref=ai_context.git_context.ref,
    )
    read_ref = resolved_ref

    loaded: list[LoadedKnowledgeFile] = []
    missing: list[MissingKnowledgeFile] = []

    for file_path in ai_context.git_context.files:
        result = knowledge_repo.get_file(ai_context.git_context.repo, read_ref, file_path)
        if isinstance(result, LoadedKnowledgeFile):
            loaded.append(result)
        else:
            missing.append(result)
            warnings.append(f"File not loaded: {file_path} ({result.reason})")

    if ai_context.mode == "archived" and ai_context.git_context.resolved_ref:
        if ai_context.git_context.resolved_ref != resolved_ref:
            warnings.append(
                "Archived AI_CONTEXT has mismatched ref and resolved_ref: "
                f"ref resolves to {resolved_ref}, resolved_ref is {ai_context.git_context.resolved_ref}."
            )

    parsed_ai_context = {
        "version": ai_context.version,
        "mode": ai_context.mode,
        "git_context": {
            "repo": ai_context.git_context.repo,
            "ref": ai_context.git_context.ref,
            "resolved_ref": resolved_ref,
            "files": ai_context.git_context.files,
        },
        "task_context": {
            "origin": ai_context.task_context.origin,
            "related_tasks": [
                _related_task_context_payload(item)
                for item in ai_context.task_context.related_tasks
            ],
        },
        "notes": ai_context.notes,
    }

    return {
        "task": _task_payload(task),
        "ai_context": {
            "present": True,
            "parsed": parsed_ai_context,
            **parsed_ai_context,
        },
        "git_files": {
            "loaded": [
                {"path": item.path, "ref": read_ref, "text": item.text}
                for item in loaded
            ],
            "missing": [
                {"path": item.path, "reason": item.reason}
                for item in missing
            ],
        },
        "linked_tasks": linked_tasks_payload,
        "attachments": _attachments_payload(task),
        "warnings": warnings,
    }


def _task_payload(task: TrackerTask) -> dict[str, Any]:
    return {
        "id": task.id,
        "title": task.title,
        "description": task.description,
        "status": task.status,
        "assignee": task.assignee,
        "author": task.author,
        "queue": task.queue,
        "type": task.type,
        "priority": task.priority,
        "components": task.components,
        "tags": task.tags,
        "linked_tasks": task.linked_tasks,
        "created_at": task.created_at,
        "updated_at": task.updated_at,
        "deadline": task.deadline,
        "comments": [
            _comment_payload(comment)
            for comment in task.comments
        ],
    }


def _comment_payload(comment: TrackerComment) -> dict[str, Any]:
    return {
        "id": comment.id,
        "text": comment.text,
        "author": comment.author,
        "updated_by": comment.updated_by,
        "created_at": comment.created_at,
        "updated_at": comment.updated_at,
        "type": comment.type,
        "transport": comment.transport,
    }


def _attachments_payload(task: TrackerTask) -> dict[str, list[dict[str, Any]]]:
    return {
        "loaded": [
            _loaded_attachment_payload(attachment)
            for attachment in task.attachments.loaded
        ],
        "skipped": [
            _skipped_attachment_payload(attachment)
            for attachment in task.attachments.skipped
        ],
    }


def _linked_tasks_payload(
    task_id: str,
    tracker: TrackerAdapter,
    related_tasks: list[RelatedTaskContext],
    warnings: list[str],
) -> dict[str, Any]:
    policy = {
        "auto_read": False,
        "full_read_requires_reason": True,
    }

    if not hasattr(tracker, "get_linked_tasks"):
        return {
            "links": [],
            "policy": policy,
            "warnings": ["Tracker adapter does not support linked task reads."],
        }

    try:
        raw = tracker.get_linked_tasks(task_id)  # type: ignore[attr-defined]
    except AgentContextError as exc:
        warning = f"Linked tasks not loaded: {exc}"
        warnings.append(warning)
        return {
            "links": [],
            "policy": policy,
            "warnings": [warning],
        }

    if not isinstance(raw, dict):
        warning = "Linked tasks not loaded: tracker returned unexpected payload."
        warnings.append(warning)
        return {
            "links": [],
            "policy": policy,
            "warnings": [warning],
        }

    links = raw.get("links")
    if not isinstance(links, list):
        warning = "Linked tasks not loaded: tracker returned payload without links list."
        warnings.append(warning)
        return {
            "links": [],
            "policy": policy,
            "warnings": [warning],
        }

    related_tasks_by_id = {
        item.task_id: item
        for item in related_tasks
    }
    payload_warnings = [
        item
        for item in raw.get("warnings", [])
        if isinstance(item, str)
    ]

    return {
        "links": [
            _linked_task_payload(item, related_tasks_by_id)
            for item in links
            if isinstance(item, dict)
        ],
        "policy": policy,
        "warnings": payload_warnings,
    }


def _linked_task_payload(
    link: dict[str, Any],
    ai_task_links_by_id: dict[str, RelatedTaskContext],
) -> dict[str, Any]:
    linked_task = link.get("linked_task")
    if not isinstance(linked_task, dict):
        linked_task = {}

    task_key = _string_value(linked_task.get("key"))
    ai_task_link = ai_task_links_by_id.get(task_key or "")

    return {
        "id": _string_value(link.get("id")),
        "relationship": _string_value(link.get("relationship")),
        "direction": _string_value(link.get("direction")),
        "inward": _string_value(link.get("inward")),
        "outward": _string_value(link.get("outward")),
        "linked_task": {
            "id": _string_value(linked_task.get("id")),
            "key": task_key,
            "display": _string_value(linked_task.get("display")),
            "self": _string_value(linked_task.get("self")),
        },
        "reason": ai_task_link.reason if ai_task_link else None,
        "content_hint": ai_task_link.content_hint if ai_task_link else None,
        "read_policy": ai_task_link.read_policy if ai_task_link else None,
        "read_status": "not_loaded",
    }


def _related_task_context_payload(item: RelatedTaskContext) -> dict[str, Any]:
    return {
        "task_id": item.task_id,
        "relation": item.relation,
        "reason": item.reason,
        "content_hint": item.content_hint,
        "read_policy": item.read_policy,
    }


def _string_value(value: Any) -> str | None:
    return value if isinstance(value, str) and value else None


def _loaded_attachment_payload(attachment: LoadedTrackerAttachment) -> dict[str, Any]:
    return {
        "id": attachment.id,
        "name": attachment.name,
        "mimetype": attachment.mimetype,
        "size": attachment.size,
        "text": attachment.text,
        "created_by": attachment.created_by,
        "created_at": attachment.created_at,
    }


def _skipped_attachment_payload(attachment: SkippedTrackerAttachment) -> dict[str, Any]:
    return {
        "id": attachment.id,
        "name": attachment.name,
        "mimetype": attachment.mimetype,
        "size": attachment.size,
        "reason": attachment.reason,
        "created_by": attachment.created_by,
        "created_at": attachment.created_at,
    }
