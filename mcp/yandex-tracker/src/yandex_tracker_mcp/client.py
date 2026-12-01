from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import quote

import requests

from .config import TrackerConfig, tracker_config_from_env
from git_context_mcp.errors import ConfigurationError, TaskNotFoundError


AGENT_NATIVE_ATTACHMENT_EXTENSIONS = {".md", ".txt", ".json", ".yaml", ".yml", ".log", ".csv"}
MAX_AGENT_NATIVE_ATTACHMENT_BYTES = 256 * 1024
ISSUE_RELATION_ALIASES = {
    "связана с": "relates",
    "связано с": "relates",
    "relates": "relates",
    "зависит от": "depends on",
    "depends on": "depends on",
    "блокирует": "is dependent by",
    "is dependent by": "is dependent by",
    "дублирует": "duplicates",
    "duplicates": "duplicates",
    "дублируется": "is duplicated by",
    "is duplicated by": "is duplicated by",
    "подзадача для": "is subtask for",
    "is subtask for": "is subtask for",
    "родительская для": "is parent task for",
    "is parent task for": "is parent task for",
    "эпик для": "is epic of",
    "is epic of": "is epic of",
    "имеет эпик": "has epic",
    "has epic": "has epic",
}


@dataclass(frozen=True)
class TrackerComment:
    id: str
    text: str
    author: dict[str, str] | None = None
    updated_by: dict[str, str] | None = None
    created_at: str | None = None
    updated_at: str | None = None
    type: str | None = None
    transport: str | None = None


@dataclass(frozen=True)
class TrackerAttachment:
    id: str
    name: str
    mimetype: str | None
    size: int | None
    content_url: str | None = None
    created_by: dict[str, str] | None = None
    created_at: str | None = None


@dataclass(frozen=True)
class LoadedTrackerAttachment:
    id: str
    name: str
    mimetype: str | None
    size: int | None
    text: str
    created_by: dict[str, str] | None = None
    created_at: str | None = None


@dataclass(frozen=True)
class SkippedTrackerAttachment:
    id: str
    name: str
    mimetype: str | None
    size: int | None
    reason: str
    created_by: dict[str, str] | None = None
    created_at: str | None = None


@dataclass(frozen=True)
class TrackerAttachments:
    loaded: list[LoadedTrackerAttachment] = field(default_factory=list)
    skipped: list[SkippedTrackerAttachment] = field(default_factory=list)


@dataclass(frozen=True)
class TrackerTask:
    id: str
    title: str
    description: str
    status: str | None
    components: list[str] = field(default_factory=list)
    linked_tasks: list[str] = field(default_factory=list)
    assignee: dict[str, str] | None = None
    author: dict[str, str] | None = None
    queue: str | None = None
    type: str | None = None
    priority: str | None = None
    tags: list[str] = field(default_factory=list)
    created_at: str | None = None
    updated_at: str | None = None
    deadline: str | None = None
    comments: list[TrackerComment] = field(default_factory=list)
    attachments: TrackerAttachments = field(default_factory=TrackerAttachments)


class TrackerAdapter(Protocol):
    """Общий интерфейс трекера для ArtelFlow.

    Адаптер другого трекера (Jira, YouGile, Kaiten…) реализует эти методы поверх
    своего API, а сервер из `server.py` вызывает только их. Шаблон — mcp/README.md.
    Возвращаемые dict — ответ API трекера как есть: агент читает его, а не схему ArtelFlow.
    """

    def get_task(self, task_id: str) -> TrackerTask:
        """Задача с полями, комментариями и текстовыми вложениями."""
        ...

    def create_task(self, payload: dict[str, Any]) -> dict[str, Any]:
        ...

    def update_task(self, task_id: str, patch: dict[str, Any]) -> dict[str, Any]:
        ...

    def add_comment(self, task_id: str, text: str) -> dict[str, Any]:
        ...

    def get_linked_tasks(self, task_id: str) -> dict[str, Any]:
        ...

    def link_tasks(self, source_task_id: str, target_task_id: str, relation: str) -> dict[str, Any]:
        ...

    def get_transitions(self, task_id: str) -> dict[str, Any]:
        """Какие переходы статуса доступны задаче сейчас."""
        ...

    def transition_task(
        self,
        task_id: str,
        transition: str,
        values: dict[str, Any] | None = None,
        comment: str | None = None,
    ) -> dict[str, Any]:
        ...

    def get_components(self, queue: str) -> dict[str, Any]:
        """Справочник компонентов очереди или проекта."""
        ...


@dataclass(frozen=True)
class YandexTrackerClient:
    token: str
    cloud_org_id: str
    base_url: str = "https://api.tracker.yandex.net/v3"

    def get_task(self, task_id: str) -> TrackerTask:
        response = self._request("GET", f"/issues/{task_id}")
        if response.status_code == 404:
            raise TaskNotFoundError(f"Tracker task not found: {task_id}")

        data = response.json()
        if not isinstance(data, dict):
            raise ConfigurationError("Yandex Tracker API returned unexpected issue payload.")

        return _tracker_task_from_yandex_issue(
            data,
            comments=self.get_comments(task_id),
            attachments=self.get_attachment_context(task_id),
        )

    def get_comments(self, task_id: str) -> list[TrackerComment]:
        comments: list[TrackerComment] = []
        after_id: str | None = None

        while True:
            params: dict[str, str | int] = {"perPage": 50}
            if after_id is not None:
                params["id"] = after_id

            response = self._request("GET", f"/issues/{task_id}/comments", params=params)

            data = response.json()
            if not isinstance(data, list):
                raise ConfigurationError("Yandex Tracker API returned unexpected comments payload.")

            page_comments = [
                _tracker_comment_from_yandex_comment(item)
                for item in data
                if isinstance(item, dict)
            ]
            comments.extend(page_comments)

            if len(page_comments) < 50:
                break
            last_id = page_comments[-1].id
            if last_id == after_id:
                break
            after_id = last_id

        return comments

    def get_attachments(self, task_id: str) -> list[TrackerAttachment]:
        response = self._request("GET", f"/issues/{task_id}/attachments")

        data = response.json()
        if not isinstance(data, list):
            raise ConfigurationError("Yandex Tracker API returned unexpected attachments payload.")

        return [
            _tracker_attachment_from_yandex_attachment(item)
            for item in data
            if isinstance(item, dict)
        ]

    def get_attachment_context(self, task_id: str) -> TrackerAttachments:
        loaded: list[LoadedTrackerAttachment] = []
        skipped: list[SkippedTrackerAttachment] = []

        for attachment in self.get_attachments(task_id):
            skip_reason = _attachment_skip_reason(attachment)
            if skip_reason is not None:
                skipped.append(_skipped_attachment(attachment, skip_reason))
                continue

            try:
                text = self.download_attachment_text(task_id, attachment)
            except ConfigurationError as exc:
                skipped.append(_skipped_attachment(attachment, f"download failed: {exc}"))
                continue

            loaded.append(
                LoadedTrackerAttachment(
                    id=attachment.id,
                    name=attachment.name,
                    mimetype=attachment.mimetype,
                    size=attachment.size,
                    text=text,
                    created_by=attachment.created_by,
                    created_at=attachment.created_at,
                )
            )

        return TrackerAttachments(loaded=loaded, skipped=skipped)

    def download_attachment_text(self, task_id: str, attachment: TrackerAttachment) -> str:
        response = self._request(
            "GET",
            self._attachment_download_url(task_id, attachment),
            absolute_url=True,
        )

        return _decode_response_text(response)

    def myself(self) -> dict[str, Any]:
        response = self._request("GET", "/myself")

        data = response.json()
        if not isinstance(data, dict):
            raise ConfigurationError("Yandex Tracker API returned unexpected myself payload.")
        return data

    def create_task(self, payload: dict[str, Any]) -> dict[str, Any]:
        request_payload = _clean_write_payload(payload)
        if "queue" not in request_payload:
            raise ConfigurationError("tracker.create_task payload must include queue.")
        if "summary" not in request_payload:
            raise ConfigurationError("tracker.create_task payload must include summary.")
        request_payload.setdefault("markupType", "md")

        response = self._request("POST", "/issues/", json=request_payload)
        data = _json_object(response, "Yandex Tracker API returned unexpected create issue payload.")

        return _issue_write_result(data)

    def update_task(self, task_id: str, patch: dict[str, Any]) -> dict[str, Any]:
        request_payload = _clean_write_payload(patch)
        if not request_payload:
            raise ConfigurationError("tracker.update_task patch must not be empty.")

        response = self._request("PATCH", f"/issues/{task_id}", json=request_payload)
        data = _json_object_or_first(response, "Yandex Tracker API returned unexpected update issue payload.")

        return _issue_write_result(data)

    def add_comment(self, task_id: str, text: str) -> dict[str, Any]:
        if not isinstance(text, str) or not text.strip():
            raise ConfigurationError("tracker.add_comment text must be a non-empty string.")

        response = self._request("POST", f"/issues/{task_id}/comments", json={"text": text.strip()})
        data = _json_object(response, "Yandex Tracker API returned unexpected comment payload.")

        return _comment_write_result(task_id, data)

    def get_linked_tasks(self, task_id: str) -> dict[str, Any]:
        response = self._request("GET", f"/issues/{task_id}/links")
        data = response.json()
        if not isinstance(data, list):
            raise ConfigurationError("Yandex Tracker API returned unexpected issue links payload.")

        return {
            "task_id": task_id,
            "links": [
                _issue_link_result(item)
                for item in data
                if isinstance(item, dict)
            ],
            "warnings": [],
        }

    def get_components(self, queue: str) -> dict[str, Any]:
        if not isinstance(queue, str) or not queue.strip():
            raise ConfigurationError("tracker.get_components queue must be a non-empty string.")

        queue_key = queue.strip()
        response = self._request("GET", f"/queues/{quote(queue_key, safe='')}/components")
        data = response.json()
        if not isinstance(data, list):
            raise ConfigurationError("Yandex Tracker API returned unexpected queue components payload.")

        components = [
            _queue_component_result(item)
            for item in data
            if isinstance(item, dict)
        ]

        return {
            "queue": queue_key,
            "components": components,
            "values": [
                item["name"]
                for item in components
                if item.get("name")
            ],
            "warnings": [],
        }

    def link_tasks(self, source_task_id: str, target_task_id: str, relation: str) -> dict[str, Any]:
        if not isinstance(source_task_id, str) or not source_task_id.strip():
            raise ConfigurationError("tracker.link_tasks source_task_id must be a non-empty string.")
        if not isinstance(target_task_id, str) or not target_task_id.strip():
            raise ConfigurationError("tracker.link_tasks target_task_id must be a non-empty string.")

        relationship = _normalize_issue_relation(relation)
        source = source_task_id.strip()
        target = target_task_id.strip()
        response = self._request(
            "POST",
            f"/issues/{source}/links",
            json={
                "relationship": relationship,
                "issue": target,
            },
            ok_statuses=(422,),
        )

        if response.status_code == 422:
            if _is_already_linked_error(response):
                return {
                    "status": "already_linked",
                    "source_task_id": source,
                    "target_task_id": target,
                    "relationship": relationship,
                    "relation_input": relation,
                    "warnings": ["Задачи уже связаны; повторная связь не создана."],
                }
            raise ConfigurationError(
                f"Yandex Tracker API error {response.status_code}: {response.text}"
            )

        data = _json_object(response, "Yandex Tracker API returned unexpected issue link payload.")
        result = _issue_link_result(data)
        result["status"] = "created"
        result["source_task_id"] = source
        result["target_task_id"] = target
        result["relationship"] = relationship
        result["relation_input"] = relation
        return result

    def get_transitions(self, task_id: str) -> dict[str, Any]:
        response = self._request("GET", f"/issues/{task_id}/transitions")
        data = response.json()
        if not isinstance(data, list):
            raise ConfigurationError("Yandex Tracker API returned unexpected issue transitions payload.")

        return {
            "task_id": task_id,
            "transitions": [
                _issue_transition_result(item)
                for item in data
                if isinstance(item, dict)
            ],
            "warnings": [],
        }

    def transition_task(
        self,
        task_id: str,
        transition: str,
        values: dict[str, Any] | None = None,
        comment: str | None = None,
    ) -> dict[str, Any]:
        if not isinstance(task_id, str) or not task_id.strip():
            raise ConfigurationError("tracker.transition_task task_id must be a non-empty string.")
        if not isinstance(transition, str) or not transition.strip():
            raise ConfigurationError("tracker.transition_task transition must be a non-empty string.")
        if values is not None and not isinstance(values, dict):
            raise ConfigurationError("tracker.transition_task values must be an object when present.")

        request_payload = _clean_write_payload(values or {})
        if comment is not None:
            if not isinstance(comment, str) or not comment.strip():
                raise ConfigurationError("tracker.transition_task comment must be a non-empty string when present.")
            request_payload["comment"] = comment.strip()

        transition_id = transition.strip()
        response = self._request(
            "POST",
            f"/issues/{task_id.strip()}/transitions/{quote(transition_id, safe='')}/_execute",
            json=request_payload,
        )
        data = response.json()
        if not isinstance(data, list):
            raise ConfigurationError("Yandex Tracker API returned unexpected transition execute payload.")

        current_response = self._request("GET", f"/issues/{task_id.strip()}")
        current = _json_object(current_response, "Yandex Tracker API returned unexpected issue payload.")

        return {
            "task_id": task_id.strip(),
            "transition": transition_id,
            "current_task": _issue_write_result(current),
            "next_transitions": [
                _issue_transition_result(item)
                for item in data
                if isinstance(item, dict)
            ],
            "warnings": [],
        }

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"OAuth {self.token}",
            "X-Cloud-Org-ID": self.cloud_org_id,
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

    def _request(
        self,
        method: str,
        path_or_url: str,
        *,
        absolute_url: bool = False,
        ok_statuses: tuple[int, ...] = (),
        **kwargs: Any,
    ) -> requests.Response:
        url = path_or_url if absolute_url else f"{self.base_url}{path_or_url}"
        response = requests.request(
            method,
            url,
            headers=self._headers(),
            timeout=30,
            **kwargs,
        )
        if response.status_code >= 400 and response.status_code not in ok_statuses:
            raise ConfigurationError(
                f"Yandex Tracker API error {response.status_code}: {response.text}"
            )

        return response

    def _attachment_download_url(self, task_id: str, attachment: TrackerAttachment) -> str:
        if attachment.content_url:
            return attachment.content_url
        return (
            f"{self.base_url}/issues/{task_id}/attachments/"
            f"{quote(attachment.id, safe='')}/{quote(attachment.name, safe='')}"
        )


def tracker_adapter_from_env(project_root: Path) -> TrackerAdapter:
    config = tracker_config_from_env(project_root)
    return tracker_adapter_from_config(config)


def tracker_adapter_from_config(config: TrackerConfig) -> TrackerAdapter:
    return YandexTrackerClient(
        token=config.token,
        cloud_org_id=config.cloud_org_id,
        base_url=config.base_url,
    )


def tracker_client_from_env(project_root: Path) -> YandexTrackerClient:
    config = tracker_config_from_env(project_root)
    return YandexTrackerClient(
        token=config.token,
        cloud_org_id=config.cloud_org_id,
        base_url=config.base_url,
    )


def _clean_write_payload(value: Any) -> Any:
    if isinstance(value, dict):
        cleaned: dict[str, Any] = {}
        for key, item in value.items():
            cleaned_item = _clean_write_payload(item)
            if cleaned_item in (None, [], {}):
                continue
            cleaned[key] = cleaned_item
        return cleaned
    if isinstance(value, list):
        return [
            cleaned_item
            for item in value
            if (cleaned_item := _clean_write_payload(item)) not in (None, [], {})
        ]
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    return value


def _is_already_linked_error(response: requests.Response) -> bool:
    try:
        data = response.json()
    except ValueError:
        return False
    if not isinstance(data, dict):
        return False
    messages = data.get("errorMessages")
    if not isinstance(messages, list):
        return False
    return any(isinstance(message, str) and "связан" in message.lower() for message in messages)


def _json_object(response: requests.Response, error_message: str) -> dict[str, Any]:
    data = response.json()
    if not isinstance(data, dict):
        raise ConfigurationError(error_message)
    return data


def _decode_response_text(response: requests.Response) -> str:
    encoding = _explicit_response_charset(response) or "utf-8"
    try:
        return response.content.decode(encoding, errors="replace")
    except LookupError:
        return response.content.decode("utf-8", errors="replace")


def _explicit_response_charset(response: requests.Response) -> str | None:
    content_type = response.headers.get("content-type", "")
    for part in content_type.split(";")[1:]:
        key, separator, value = part.strip().partition("=")
        if separator and key.lower() == "charset":
            charset = value.strip().strip("\"'")
            return charset or None
    return None


def _json_object_or_first(response: requests.Response, error_message: str) -> dict[str, Any]:
    data = response.json()
    if isinstance(data, dict):
        return data
    if isinstance(data, list) and data and isinstance(data[0], dict):
        return data[0]
    raise ConfigurationError(error_message)


def _issue_write_result(data: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": _string_or_number_value(data.get("id")),
        "key": _string_value(data.get("key")),
        "summary": _string_value(data.get("summary")),
        "self": _string_value(data.get("self")),
        "status": _entity_label(data.get("status")),
        "assignee": _user_ref(data.get("assignee")),
        "queue": _entity_label(data.get("queue")),
        "tags": _entity_list(data.get("tags")),
        "followers": _entity_list(data.get("followers")),
        "sprint": _entity_list(data.get("sprint")),
        "created_at": _string_value(data.get("createdAt")) or _string_value(data.get("created_at")),
        "updated_at": _string_value(data.get("updatedAt")) or _string_value(data.get("updated_at")),
    }


def _comment_write_result(task_id: str, data: dict[str, Any]) -> dict[str, Any]:
    return {
        "task_id": task_id,
        "id": _string_value(data.get("longId")) or _string_or_number_value(data.get("id")),
        "text": _string_value(data.get("text")) or "",
        "author": _user_ref(data.get("createdBy")),
        "created_at": _string_value(data.get("createdAt")) or _string_value(data.get("created_at")),
        "updated_at": _string_value(data.get("updatedAt")) or _string_value(data.get("updated_at")),
    }


def _issue_link_result(data: dict[str, Any]) -> dict[str, Any]:
    link_type = data.get("type") if isinstance(data.get("type"), dict) else {}
    linked_issue = data.get("object") if isinstance(data.get("object"), dict) else {}

    return {
        "id": _string_or_number_value(data.get("id")),
        "self": _string_value(data.get("self")),
        "relationship": _string_value(link_type.get("id")),
        "inward": _string_value(link_type.get("inward")),
        "outward": _string_value(link_type.get("outward")),
        "direction": _string_value(data.get("direction")),
        "linked_task": {
            "id": _string_value(linked_issue.get("id")),
            "key": _string_value(linked_issue.get("key")),
            "display": _string_value(linked_issue.get("display")),
            "self": _string_value(linked_issue.get("self")),
        },
        "created_by": _user_ref(data.get("createdBy")),
        "updated_by": _user_ref(data.get("updatedBy")),
        "created_at": _string_value(data.get("createdAt")) or _string_value(data.get("created_at")),
        "updated_at": _string_value(data.get("updatedAt")) or _string_value(data.get("updated_at")),
    }


def _queue_component_result(data: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": _string_or_number_value(data.get("id")),
        "self": _string_value(data.get("self")),
        "name": _string_value(data.get("name")),
        "description": _string_value(data.get("description")),
        "lead": _user_ref(data.get("lead")),
        "assign_auto": data.get("assignAuto") if isinstance(data.get("assignAuto"), bool) else None,
    }


def _issue_transition_result(data: dict[str, Any]) -> dict[str, Any]:
    to = data.get("to") if isinstance(data.get("to"), dict) else {}
    screen = data.get("screen") if isinstance(data.get("screen"), dict) else {}

    return {
        "id": _string_value(data.get("id")),
        "self": _string_value(data.get("self")),
        "display": _string_value(data.get("display")),
        "to": {
            "id": _string_or_number_value(to.get("id")),
            "key": _string_value(to.get("key")),
            "display": _string_value(to.get("display")),
            "self": _string_value(to.get("self")),
        },
        "screen": {
            "id": _string_or_number_value(screen.get("id")),
            "self": _string_value(screen.get("self")),
        } if screen else None,
    }


def _normalize_issue_relation(relation: str) -> str:
    if not isinstance(relation, str) or not relation.strip():
        raise ConfigurationError("Issue relation must be a non-empty string.")

    normalized = " ".join(relation.strip().lower().split())
    relationship = ISSUE_RELATION_ALIASES.get(normalized)
    if relationship is None:
        allowed = ", ".join(sorted(ISSUE_RELATION_ALIASES))
        raise ConfigurationError(f"Unsupported issue relation: {relation}. Allowed values: {allowed}.")
    return relationship


def _tracker_task_from_yandex_issue(
    data: dict[str, Any],
    comments: list[TrackerComment] | None = None,
    attachments: TrackerAttachments | None = None,
) -> TrackerTask:
    task_id = _string_value(data.get("key")) or _string_value(data.get("id"))
    title = _string_value(data.get("summary"))
    description = _string_value(data.get("description")) or ""
    status = _entity_label(data.get("status"))
    components = _entity_list(data.get("components"))

    if task_id is None:
        raise ConfigurationError("Yandex Tracker issue payload has no key/id.")
    if title is None:
        raise ConfigurationError("Yandex Tracker issue payload has no summary.")

    return TrackerTask(
        id=task_id,
        title=title,
        description=description,
        status=status,
        components=components,
        linked_tasks=_linked_tasks(data.get("links")),
        assignee=_user_ref(data.get("assignee")),
        author=_user_ref(data.get("createdBy")) or _user_ref(data.get("author")),
        queue=_entity_label(data.get("queue")),
        type=_entity_label(data.get("type")) or _entity_label(data.get("issueType")),
        priority=_entity_label(data.get("priority")),
        tags=_entity_list(data.get("tags")),
        created_at=_string_value(data.get("createdAt")) or _string_value(data.get("created_at")),
        updated_at=_string_value(data.get("updatedAt")) or _string_value(data.get("updated_at")),
        deadline=_string_value(data.get("deadline")) or _string_value(data.get("dueDate")),
        comments=comments or [],
        attachments=attachments or TrackerAttachments(),
    )


def _tracker_comment_from_yandex_comment(data: dict[str, Any]) -> TrackerComment:
    comment_id = _string_value(data.get("longId")) or _string_or_number_value(data.get("id"))
    if comment_id is None:
        raise ConfigurationError("Yandex Tracker comment payload has no id/longId.")

    return TrackerComment(
        id=comment_id,
        text=_string_value(data.get("text")) or "",
        author=_user_ref(data.get("createdBy")),
        updated_by=_user_ref(data.get("updatedBy")),
        created_at=_string_value(data.get("createdAt")) or _string_value(data.get("created_at")),
        updated_at=_string_value(data.get("updatedAt")) or _string_value(data.get("updated_at")),
        type=_string_value(data.get("type")),
        transport=_string_value(data.get("transport")),
    )


def _tracker_attachment_from_yandex_attachment(data: dict[str, Any]) -> TrackerAttachment:
    attachment_id = _string_or_number_value(data.get("id"))
    name = _string_value(data.get("name")) or _string_value(data.get("display"))
    if attachment_id is None:
        raise ConfigurationError("Yandex Tracker attachment payload has no id.")
    if name is None:
        raise ConfigurationError("Yandex Tracker attachment payload has no name/display.")

    return TrackerAttachment(
        id=attachment_id,
        name=name,
        mimetype=_string_value(data.get("mimetype")),
        size=_int_value(data.get("size")),
        content_url=_string_value(data.get("content")),
        created_by=_user_ref(data.get("createdBy")),
        created_at=_string_value(data.get("createdAt")) or _string_value(data.get("created_at")),
    )


def _string_value(value: Any) -> str | None:
    if isinstance(value, str) and value:
        return value
    return None


def _string_or_number_value(value: Any) -> str | None:
    if isinstance(value, str) and value:
        return value
    if isinstance(value, int):
        return str(value)
    return None


def _int_value(value: Any) -> int | None:
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.isdigit():
        return int(value)
    return None


def _entity_label(value: Any) -> str | None:
    if isinstance(value, str) and value:
        return value
    if not isinstance(value, dict):
        return None

    for key in ("display", "name", "key", "login", "id"):
        candidate = value.get(key)
        if isinstance(candidate, str) and candidate:
            return candidate
    return None


def _entity_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []

    result: list[str] = []
    for item in value:
        label = _entity_label(item)
        if label is not None:
            result.append(label)

    return result


def _user_ref(value: Any) -> dict[str, str] | None:
    if not isinstance(value, dict):
        return None

    result: dict[str, str] = {}
    for source_key, target_key in (
        ("display", "display"),
        ("displayName", "display"),
        ("name", "display"),
        ("login", "login"),
        ("id", "id"),
        ("email", "email"),
    ):
        candidate = value.get(source_key)
        if isinstance(candidate, str) and candidate:
            result[target_key] = candidate

    return result or None


def _linked_tasks(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []

    result: list[str] = []
    for item in value:
        if isinstance(item, str) and item:
            result.append(item)
            continue
        if not isinstance(item, dict):
            continue

        for candidate in (
            item.get("key"),
            item.get("issue"),
            _entity_label(item.get("object")),
            _entity_label(item.get("issue")),
        ):
            if isinstance(candidate, str) and candidate:
                result.append(candidate)
                break

    return result


def _attachment_skip_reason(attachment: TrackerAttachment) -> str | None:
    if attachment.size is None:
        return "unknown file size"
    if attachment.size > MAX_AGENT_NATIVE_ATTACHMENT_BYTES:
        return f"file too large: {attachment.size} bytes"
    if _attachment_extension(attachment.name) not in AGENT_NATIVE_ATTACHMENT_EXTENSIONS:
        return "not agent-native file type"
    return None


def _attachment_extension(name: str) -> str:
    return Path(name).suffix.lower()


def _skipped_attachment(attachment: TrackerAttachment, reason: str) -> SkippedTrackerAttachment:
    return SkippedTrackerAttachment(
        id=attachment.id,
        name=attachment.name,
        mimetype=attachment.mimetype,
        size=attachment.size,
        reason=reason,
        created_by=attachment.created_by,
        created_at=attachment.created_at,
    )
