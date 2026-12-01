import pytest

from git_context_mcp.errors import GitTaskError
from git_context_mcp.git_tasks import (
    BoardMeta,
    TaskFile,
    TaskLink,
    normalize_key,
    parse_meta,
    parse_task,
    serialize_meta,
    serialize_task,
)
from git_context_mcp.yaml_support import dump_yaml


SAMPLE = """---
key: DEMO-01J9X8ZK7QF
board: DEMO
title: Короткий результат
status: open
sprint: Спринт 1
assignee: null
role: backend-разработчик
observers: []
components: []
tags:
  - mvp
created_at: '2026-06-26'
updated_at: '2026-06-26'
resolution: null
---

## Связи
- [[DEMO-43]] relates — связано с переходом

## Контекстные файлы
- [[domains/x.md]] — контекст

## Описание

Постановка.

## Критерии приёмки

- Первое
- Второе
"""


def test_parse_sample() -> None:
    task = parse_task(SAMPLE)
    assert task.key == "DEMO-01J9X8ZK7QF"
    assert task.board == "DEMO"
    assert task.title == "Короткий результат"
    assert task.status == "open"
    assert task.priority == "normal"  # legacy card without priority
    assert task.sprint == "Спринт 1"
    assert task.assignee is None
    assert task.tags == ["mvp"]
    assert task.links[0].to == "[[DEMO-43]]"
    assert task.links[0].type == "relates"
    assert task.links[0].reason == "связано с переходом"
    assert task.context_files[0].path == "domains/x.md"
    assert task.context_files[0].reason == "контекст"
    assert task.sections["Описание"] == "Постановка."
    assert task.sections["Критерии приёмки"] == "- Первое\n- Второе"
    assert "Связи" not in task.sections
    assert "Контекстные файлы" not in task.sections


def test_multi_word_link_types_survive_round_trip() -> None:
    text = SAMPLE.replace(
        "- [[DEMO-43]] relates — связано с переходом",
        "- [[DEMO-43]] relates — связано с переходом\n"
        "- [[DEMO-44]] depends on — использует API\n"
        "- [[DEMO-45]] is dependent by — блокирует\n"
        "- [[DEMO-46]] duplicates",
    )

    task = parse_task(text)
    assert [(link.to, link.type, link.reason) for link in task.links] == [
        ("[[DEMO-43]]", "relates", "связано с переходом"),
        ("[[DEMO-44]]", "depends on", "использует API"),
        ("[[DEMO-45]]", "is dependent by", "блокирует"),
        ("[[DEMO-46]]", "duplicates", None),
    ]

    again = parse_task(serialize_task(task))
    assert [(link.to, link.type, link.reason) for link in again.links] == [
        (link.to, link.type, link.reason) for link in task.links
    ]


def test_serialize_round_trip_is_idempotent() -> None:
    task = TaskFile(
        key="DEMO-01J9X8ZK7QF",
        board="DEMO",
        title="Заголовок",
        status="in_progress",
        priority="high",
        sprint="Спринт 1",
        assignee="42",
        components=["Agent/MCP"],
        tags=["mvp"],
        links=[TaskLink(to="[[DEMO-43]]", type="relates", reason="r")],
        created_at="2026-06-26",
        updated_at="2026-06-26",
        sections={"Описание": "Текст", "Критерии приёмки": "- A\n- B"},
    )
    text1 = serialize_task(task)
    parsed = parse_task(text1)
    text2 = serialize_task(parsed)
    assert text1 == text2
    assert parsed.title == "Заголовок"
    assert parsed.priority == "high"
    assert parsed.links[0].reason == "r"
    assert parsed.created_at == "2026-06-26"
    assert "links" not in text1.split("---")[1]  # not in frontmatter


def test_observers_round_trip() -> None:
    task = TaskFile(
        key="DEMO-01J9X8ZK7QF",
        board="DEMO",
        title="T",
        observers=["Мария", "Олег"],
    )
    parsed = parse_task(serialize_task(task))
    assert parsed.observers == ["Мария", "Олег"]


@pytest.mark.parametrize("priority", ["urgent", None, 1])
def test_parse_task_rejects_invalid_priority(priority) -> None:
    frontmatter = dump_yaml(
        {"key": "DEMO-1", "board": "DEMO", "title": "T", "priority": priority}
    )
    with pytest.raises(GitTaskError, match="Unknown priority"):
        parse_task(f"---\n{frontmatter}---\n")


def test_normalize_key_accepts_ulid_and_numeric() -> None:
    assert normalize_key("DEMO-01J9X8ZK7QF") == "DEMO-01J9X8ZK7QF"
    assert normalize_key(" DEMO-45 ") == "DEMO-45"


@pytest.mark.parametrize("bad", ["", "DEMO", "../etc", "DEMO-../x", "a/b-1"])
def test_normalize_key_rejects_unsafe(bad: str) -> None:
    with pytest.raises(GitTaskError):
        normalize_key(bad)


def test_parse_task_requires_frontmatter() -> None:
    with pytest.raises(GitTaskError):
        parse_task("no frontmatter here")


def test_parse_task_rejects_legacy_links_frontmatter() -> None:
    with pytest.raises(GitTaskError, match="body sections"):
        parse_task(
            """---
key: DEMO-1
board: DEMO
title: T
links: []
---

## Описание

T
"""
        )


def test_parse_task_rejects_legacy_context_files_frontmatter() -> None:
    with pytest.raises(GitTaskError, match="Контекстные файлы"):
        parse_task(
            """---
key: DEMO-1
board: DEMO
title: T
context_files:
  - domains/x.md
---

## Описание

T
"""
        )


def test_meta_round_trip() -> None:
    meta = BoardMeta(
        board="DEMO",
        current_sprint="Спринт 1",
        next_task_number=48,
        sprints=[{"name": "Спринт 1", "status": "active", "tracker_sprint_id": "1"}],
    )
    parsed = parse_meta(serialize_meta(meta))
    assert parsed.board == "DEMO"
    assert parsed.current_sprint == "Спринт 1"
    assert parsed.next_task_number == 48
    assert parsed.sprint_names() == ["Спринт 1"]
    assert parsed.statuses == ["open", "in_progress", "need_info", "closed"]


@pytest.mark.parametrize("value", ["0", "true"])
def test_meta_rejects_invalid_next_task_number(value: str) -> None:
    with pytest.raises(GitTaskError):
        parse_meta(f"board: DEMO\nnext_task_number: {value}\n")


def test_outcome_section_renders_before_comments_and_round_trips() -> None:
    task = parse_task(SAMPLE)
    task.sections["Итог"] = "Решение принято."

    text = serialize_task(task)

    assert text.index("## Итог") < text.index("## Комментарии")
    assert parse_task(text).sections["Итог"] == "Решение принято."
    assert serialize_task(parse_task(text)) == text
