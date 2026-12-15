from datetime import date
from pathlib import Path

import pytest

from git_context_mcp.errors import GitTaskError
from git_context_mcp.git_tasks import GitTaskStore
from git_context_mcp.git_tasks.format import TaskFile


ALLOWED = {"components": ["Agent/MCP", "Backend"], "tags": ["mvp", "tech-debt"]}


def _make_board(tmp_path: Path) -> GitTaskStore:
    board_root = tmp_path / "boards" / "DEMO"
    board_root.mkdir(parents=True)
    (board_root / "_meta.yaml").write_text(
        "board: DEMO\n"
        "current_sprint: Спринт 1\n"
        "next_task_number: 48\n"
        "sprints:\n"
        "  - name: Спринт 1\n"
        "    status: active\n"
        "    tracker_sprint_id: '1'\n"
        "statuses: [open, in_progress, need_info, closed]\n",
        encoding="utf-8",
    )
    return GitTaskStore(board_root)


def test_create_and_read(tmp_path: Path) -> None:
    store = _make_board(tmp_path)
    task = store.create(
        {
            "title": "Сделать git-backend",
            "sprint": "Спринт 1",
            "components": ["Agent/MCP"],
            "tags": ["mvp"],
            "description": "Постановка.",
            "acceptance_criteria": ["A", "B"],
        },
        allowed=ALLOWED,
        today=date(2026, 6, 26),
    )
    assert task.key == "DEMO-48"
    assert task.created_at == "2026-06-26"
    assert task.priority == "normal"
    assert store.meta().next_task_number == 49

    read_back = store.read(task.key)
    assert read_back.title == "Сделать git-backend"
    assert read_back.priority == "normal"
    assert read_back.sprint == "Спринт 1"
    assert read_back.sections["Критерии приёмки"] == "- A\n- B"
    assert read_back.sections["Описание"] == "Постановка."


def test_create_and_update_observers(tmp_path: Path) -> None:
    store = _make_board(tmp_path)
    task = store.create({"title": "x", "observers": ["Мария"]}, allowed=ALLOWED)
    assert task.observers == ["Мария"]
    updated = store.update(task.key, {"observers": ["Мария", "Олег"]}, allowed=ALLOWED)
    assert updated.observers == ["Мария", "Олег"]
    assert store.read(task.key).observers == ["Мария", "Олег"]


def test_priority_create_update_without_status_change(tmp_path: Path) -> None:
    store = _make_board(tmp_path)
    task = store.create({"title": "x", "priority": "high"}, allowed=ALLOWED)
    assert store.read(task.key).priority == "high"
    updated = store.update(task.key, {"priority": "low"}, allowed=ALLOWED)
    assert updated.priority == "low"
    assert updated.status == "open"


@pytest.mark.parametrize("priority", ["urgent", None, 1])
def test_create_rejects_invalid_priority(tmp_path: Path, priority) -> None:
    store = _make_board(tmp_path)
    with pytest.raises(GitTaskError, match="Unknown priority"):
        store.create({"title": "x", "priority": priority}, allowed=ALLOWED)


def test_update_rejects_invalid_priority_without_writing(tmp_path: Path) -> None:
    store = _make_board(tmp_path)
    task = store.create({"title": "x"}, allowed=ALLOWED)
    with pytest.raises(GitTaskError, match="Unknown priority"):
        store.update(task.key, {"priority": "urgent"}, allowed=ALLOWED)
    assert store.read(task.key).priority == "normal"


def test_create_rejects_unknown_tag(tmp_path: Path) -> None:
    store = _make_board(tmp_path)
    with pytest.raises(GitTaskError):
        store.create({"title": "x", "tags": ["nope"]}, allowed=ALLOWED)


def test_create_rejects_unknown_sprint(tmp_path: Path) -> None:
    store = _make_board(tmp_path)
    with pytest.raises(GitTaskError):
        store.create({"title": "x", "sprint": "Спринт 99"}, allowed=ALLOWED)


def test_create_defaults_to_current_sprint_when_sprint_absent(tmp_path: Path) -> None:
    store = _make_board(tmp_path)
    task = store.create({"title": "regular item"}, allowed=ALLOWED)
    assert task.sprint == "Спринт 1"


def test_create_allows_backlog_only_with_explicit_null(tmp_path: Path) -> None:
    store = _make_board(tmp_path)
    task = store.create({"title": "backlog item", "sprint": None}, allowed=ALLOWED)
    assert task.sprint is None


def test_list_skips_context_files(tmp_path: Path) -> None:
    store = _make_board(tmp_path)
    task = store.create({"title": "one"}, allowed=ALLOWED)
    # hot context now lives in contexts/<BOARD>/, not in tasks/; the .context.md
    # filter in list() is kept defensively — verify it still works if such a file
    # somehow ends up in tasks/.
    (store.tasks_dir / f"{task.key}.context.md").write_text("# hot", encoding="utf-8")
    listed = store.list()
    assert [t.key for t in listed] == [task.key]


def test_set_status_valid_transition_and_resolution(tmp_path: Path) -> None:
    store = _make_board(tmp_path)
    task = store.create({"title": "one"}, allowed=ALLOWED)
    store.set_status(task.key, "in_progress")
    closed = store.set_status(task.key, "closed")
    assert closed.status == "closed"
    assert closed.resolution == "done"
    reopened = store.set_status(task.key, "open")
    assert reopened.status == "open"
    assert reopened.resolution is None


def test_close_as_declined_and_resolution_only_on_close(tmp_path: Path) -> None:
    store = _make_board(tmp_path)
    task = store.create({"title": "one"}, allowed=ALLOWED)
    with pytest.raises(GitTaskError, match="only when closing"):
        store.set_status(task.key, "in_progress", resolution="declined")
    with pytest.raises(GitTaskError, match="Unknown resolution"):
        store.set_status(task.key, "closed", resolution="fixed")
    declined = store.set_status(task.key, "closed", resolution="declined")
    assert declined.resolution == "declined"
    assert store.read(task.key).resolution == "declined"


def test_resources_validated_and_written_only_when_set(tmp_path: Path) -> None:
    store = _make_board(tmp_path)
    actions = {"prod-db": {"миграция схемы": "deny", "чтение запросами": "allow"}}
    plain = store.create({"title": "без ресурсов"}, resource_actions=actions)
    assert "resources" not in store.task_path(plain.key).read_text(encoding="utf-8")

    task = store.create(
        {"title": "миграция", "resources": ["prod-db: миграция схемы"]}, resource_actions=actions
    )
    assert store.read(task.key).resources == ["prod-db: миграция схемы"]

    for bad, message in (
        ("prod: выкатка", "ресурса 'prod' нет"),
        ("prod-db", "нужно «prod-db: <действие>»"),
        ("prod-db: удаление", "нет действия 'удаление'"),
    ):
        with pytest.raises(GitTaskError, match=message):
            store.update(task.key, {"resources": [bad]}, resource_actions=actions)


def test_set_status_invalid_transition(tmp_path: Path) -> None:
    store = _make_board(tmp_path)
    task = store.create({"title": "one"}, allowed=ALLOWED)
    store.set_status(task.key, "closed")
    with pytest.raises(GitTaskError):
        store.set_status(task.key, "in_progress")  # closed -> in_progress not allowed


def test_add_link(tmp_path: Path) -> None:
    store = _make_board(tmp_path)
    task = store.create({"title": "one"}, allowed=ALLOWED)
    updated = store.add_link(task.key, {"to": "[[DEMO-43]]", "type": "relates", "reason": "r"})
    assert updated.links[0].to == "[[DEMO-43]]"
    assert store.read(task.key).links[0].type == "relates"


def test_update_validates_components(tmp_path: Path) -> None:
    store = _make_board(tmp_path)
    task = store.create({"title": "one"}, allowed=ALLOWED)
    with pytest.raises(GitTaskError):
        store.update(task.key, {"components": ["Nope"]}, allowed=ALLOWED)
    ok = store.update(task.key, {"components": ["Backend"]}, allowed=ALLOWED)
    assert ok.components == ["Backend"]


def test_create_duplicate_key_guard(tmp_path: Path) -> None:
    store = _make_board(tmp_path)
    task = store.create({"title": "one"}, allowed=ALLOWED)
    with pytest.raises(GitTaskError):
        store.write(task)  # already exists, overwrite=False


def test_create_skips_existing_number_and_updates_meta(tmp_path: Path) -> None:
    store = _make_board(tmp_path)
    store.write(TaskFile(key="DEMO-48", board="DEMO", title="existing"))

    task = store.create({"title": "new"}, allowed=ALLOWED)

    assert task.key == "DEMO-49"
    assert store.meta().next_task_number == 50


def test_meta_missing_raises(tmp_path: Path) -> None:
    store = GitTaskStore(tmp_path / "boards" / "EMPTY")
    with pytest.raises(GitTaskError):
        store.meta()


PEOPLE = ["maria", "oleg"]


def test_create_rejects_people_outside_roster(tmp_path: Path) -> None:
    store = _make_board(tmp_path)
    with pytest.raises(GitTaskError, match="Рауль Губаз"):
        store.create({"title": "x", "assignee": "Рауль Губаз"}, allowed=ALLOWED, people=PEOPLE)
    with pytest.raises(GitTaskError, match="Олег"):
        store.create({"title": "x", "observers": ["maria", "Олег"]}, allowed=ALLOWED, people=PEOPLE)
    task = store.create(
        {"title": "x", "assignee": "oleg", "observers": ["maria"]}, allowed=ALLOWED, people=PEOPLE
    )
    assert task.assignee == "oleg"


def test_update_rejects_people_outside_roster_without_writing(tmp_path: Path) -> None:
    store = _make_board(tmp_path)
    task = store.create({"title": "x", "assignee": "maria"}, allowed=ALLOWED, people=PEOPLE)
    with pytest.raises(GitTaskError, match="Maria"):
        store.update(task.key, {"assignee": "Maria"}, allowed=ALLOWED, people=PEOPLE)
    assert store.read(task.key).assignee == "maria"
    updated = store.update(task.key, {"assignee": None}, allowed=ALLOWED, people=PEOPLE)
    assert updated.assignee is None
