import asyncio
from pathlib import Path

import git_context_mcp.server as server


def _add_board(knowledge_root: Path, board_name: str, next_task_number: int = 1) -> None:
    board = knowledge_root / "boards" / board_name
    (board / "tasks").mkdir(parents=True)
    (board / "_meta.yaml").write_text(
        f"board: {board_name}\n"
        "current_sprint: null\n"
        f"next_task_number: {next_task_number}\n"
        "sprints: []\n"
        "statuses: [open, in_progress, need_info, closed]\n",
        encoding="utf-8",
    )


def _layout(tmp_path: Path, monkeypatch) -> Path:
    project_root = tmp_path / "artelflow" / "mcp" / "git-context"
    core_root = tmp_path / "artelflow" / "core"
    knowledge_root = tmp_path / "agent-knowledge"
    (project_root / "src" / "git_context_mcp").mkdir(parents=True)
    (knowledge_root / ".git").mkdir(parents=True)
    monkeypatch.setenv("ARTELFLOW_WORKSPACE", str(knowledge_root))
    monkeypatch.setenv("ARTELFLOW_CORE", str(core_root))

    board = knowledge_root / "boards" / "DEMO"
    (board / "tasks").mkdir(parents=True)
    (board / "_meta.yaml").write_text(
        "board: DEMO\n"
        "current_sprint: Спринт 1\n"
        "next_task_number: 48\n"
        "sprints:\n"
        "  - name: Спринт 1\n"
        "    status: active\n"
        "statuses: [open, in_progress, need_info, closed]\n",
        encoding="utf-8",
    )

    catalogs = core_root / "catalogs"
    catalogs.mkdir(parents=True)
    project_data = knowledge_root / "domains" / "project"
    project_data.mkdir(parents=True)
    (project_data / "values.yaml").write_text(
        "components:\n"
        "  - value: Agent/MCP\n"
        "    description: d\n"
        "tags:\n"
        "  - value: mvp\n"
        "    description: d\n",
        encoding="utf-8",
    )
    (catalogs / "task-catalog.yaml").write_text(
        "fields:\n"
        "  role:\n"
        "    allowed_values:\n"
        "      - value: devops-инженер\n"
        "        contract: roles/devops-agent.md\n",
        encoding="utf-8",
    )
    (catalogs / "models.json").write_text(
        '{"tiers": {"strong": "s", "medium": "m", "cheap": "c"}, "roles": {"devops-инженер": "medium"}}',
        encoding="utf-8",
    )
    (project_data / "team.md").write_text(
        "# Team Responsibilities\n\n"
        "## Участники\n\n"
        "### Мария\n\n"
        "```yaml\n"
        "id: maria\n"
        "display_name: Мария Пример\n"
        "tracker_login: maria-example\n"
        "roles:\n"
        "  - devops-инженер\n"
        "```\n\n"
        "### MCP Bot\n\n"
        "```yaml\n"
        "id: mcp-bot\n"
        "display_name: Мария Пример\n"
        "tracker_login: bot-example\n"
        "type: technical_user\n"
        "roles:\n"
        "  - mcp-technical-user\n"
        "```\n",
        encoding="utf-8",
    )

    (knowledge_root / "domains" / "x.md").write_text("# X\n\nЗнание.", encoding="utf-8")
    (core_root / "roles").mkdir()
    (core_root / "roles" / "devops-agent.md").write_text(
        "# Deploy Agent\n\nДоговор роли.", encoding="utf-8"
    )

    monkeypatch.setattr(server, "default_project_root", lambda: project_root)
    return project_root


def _call(name: str, args: dict):
    return asyncio.run(server.mcp.call_tool(name, args))


def test_git_tools_registered() -> None:
    async def run() -> None:
        names = [tool.name for tool in await server.mcp.list_tools()]
        for expected in (
            "task.prepare",
            "task.create",
            "task.get",
            "task.inspect",
            "task.update",
            "task.set_status",
            "task.link",
            "task.comment",
            "context.build",
        ):
            assert expected in names

    asyncio.run(run())


def test_prepare_then_create_get(tmp_path, monkeypatch) -> None:
    _layout(tmp_path, monkeypatch)

    _, prepared = _call(
        "task.prepare",
        {"draft": {"title": "Сделать X", "role": "devops-инженер", "sprint": "Спринт 1", "components": ["Agent/MCP"]}},
    )
    assert prepared["requires_confirmation"] is True
    assert "Сделать X" in prepared["preview"]
    assert prepared["living_context"]["current_sprint"] == "Спринт 1"
    assert prepared["priority"] == "normal"
    assert "Приоритет: normal" in prepared["preview"]
    assert prepared["living_context"]["valid_priorities"] == ["low", "normal", "high"]
    assert prepared["living_context"]["valid_components"] == ["Agent/MCP"]
    assert prepared["living_context"]["valid_tags"] == ["mvp"]
    assert prepared["living_context"]["valid_roles"] == [
        {"value": "devops-инженер", "contract": "roles/devops-agent.md"}
    ]
    assert prepared["living_context"]["available_assignees"] == [
        {
            "id": "maria",
            "display_name": "Мария Пример",
            "tracker_login": "maria-example",
            "roles": ["devops-инженер"],
        }
    ]
    assert prepared["knowledge_gate"]["workflow"] == "core/workflows/writing-for-agents.md"
    assert "domains/" in prepared["knowledge_gate"]["target_dirs"]

    _, created = _call(
        "task.create",
        {
            "draft": {
                "title": "Сделать X",
                "role": "devops-инженер",
                "sprint": "Спринт 1",
                "components": ["Agent/MCP"],
                "tags": ["mvp"],
                "description": "Постановка.",
                "context_files": [{"path": "domains/x.md", "reason": "нужно"}],
            }
        },
    )
    key = created["key"]
    assert key == "DEMO-48"
    assert created["sprint"] == "Спринт 1"
    assert created["priority"] == "normal"

    _, got = _call("task.get", {"key": key})
    assert got["title"] == "Сделать X"
    assert got["priority"] == "normal"
    assert got["sections"]["Описание"] == "Постановка."
    assert got["context_files"][0]["path"] == "domains/x.md"
    assert "links" not in got.get("sections", {})


def test_prepare_and_create_require_known_role(tmp_path, monkeypatch) -> None:
    _layout(tmp_path, monkeypatch)

    with __import__("pytest").raises(Exception):
        _call("task.prepare", {"draft": {"title": "Без роли"}})
    with __import__("pytest").raises(Exception):
        _call("task.create", {"draft": {"title": "Неизвестная", "role": "архитектор"}})


def test_priority_tool_contract(tmp_path, monkeypatch) -> None:
    _layout(tmp_path, monkeypatch)
    draft = {"title": "Приоритетная", "role": "devops-инженер", "priority": "high"}

    _, prepared = _call("task.prepare", {"draft": draft})
    assert prepared["priority"] == "high"
    assert "Приоритет: high" in prepared["preview"]

    _, created = _call("task.create", {"draft": draft})
    assert created["priority"] == "high"

    _, updated = _call("task.update", {"key": created["key"], "patch": {"priority": "low"}})
    assert updated["priority"] == "low"
    assert updated["status"] == "open"

    _, inspected = _call("task.inspect", {"key": created["key"]})
    assert inspected["priority"] == "low"
    _, context = _call("context.build", {"key": created["key"]})
    assert context["task"]["priority"] == "low"

    with __import__("pytest").raises(Exception):
        _call("task.prepare", {"draft": {**draft, "priority": "urgent"}})
    with __import__("pytest").raises(Exception):
        _call("task.create", {"draft": {**draft, "priority": "urgent"}})
    with __import__("pytest").raises(Exception):
        _call("task.update", {"key": created["key"], "patch": {"priority": "urgent"}})


def test_default_board_is_the_only_board(tmp_path, monkeypatch) -> None:
    _layout(tmp_path, monkeypatch)
    _, prepared = _call("task.prepare", {"draft": {"title": "Новая задача", "role": "devops-инженер"}})
    assert prepared["board"] == "DEMO"


def test_several_boards_need_default_flag(tmp_path, monkeypatch) -> None:
    _layout(tmp_path, monkeypatch)
    knowledge_root = tmp_path / "agent-knowledge"
    _add_board(knowledge_root, "OTHER")
    draft = {"title": "Новая задача", "role": "devops-инженер"}
    with __import__("pytest").raises(Exception, match="default: true"):
        _call("task.prepare", {"draft": draft})

    meta = knowledge_root / "boards" / "OTHER" / "_meta.yaml"
    meta.write_text(meta.read_text(encoding="utf-8") + "default: true\n", encoding="utf-8")

    _, prepared = _call("task.prepare", {"draft": {"title": "Новая задача", "role": "devops-инженер"}})
    assert prepared["board"] == "OTHER"

    _, created = _call("task.create", {"draft": {"title": "Новая задача", "role": "devops-инженер"}})
    assert created["key"] == "OTHER-1"
    assert created["board"] == "OTHER"


def test_key_based_tools_infer_board(tmp_path, monkeypatch) -> None:
    project_root = _layout(tmp_path, monkeypatch)
    knowledge_root = tmp_path / "agent-knowledge"
    _add_board(knowledge_root, "OTHER")

    _, first = _call("task.create", {"board": "OTHER", "draft": {"title": "A", "role": "devops-инженер"}})
    _, second = _call("task.create", {"board": "OTHER", "draft": {"title": "B", "role": "devops-инженер"}})

    _, got = _call("task.get", {"key": first["key"]})
    assert got["board"] == "OTHER"

    _, inspected = _call("task.inspect", {"key": first["key"]})
    assert inspected["key"] == first["key"]

    _, updated = _call("task.update", {"key": first["key"], "patch": {"title": "A2"}})
    assert updated["title"] == "A2"

    _, progressed = _call("task.set_status", {"key": first["key"], "target": "in_progress"})
    assert progressed["status"] == "in_progress"

    _, commented = _call("task.comment", {"key": first["key"], "text": "заметка"})
    assert "заметка" in commented["sections"]["Комментарии"]

    _, linked = _call(
        "task.link",
        {"source_key": first["key"], "target_key": second["key"], "relation": "relates"},
    )
    assert linked["links"][0]["to"] == f"[[{second['key']}]]"

    _, context = _call("context.build", {"key": first["key"]})
    assert context["task"]["board"] == "OTHER"


def test_key_and_explicit_board_must_match(tmp_path, monkeypatch) -> None:
    project_root = _layout(tmp_path, monkeypatch)
    knowledge_root = tmp_path / "agent-knowledge"
    _add_board(knowledge_root, "OTHER")
    _, created = _call("task.create", {"board": "OTHER", "draft": {"title": "A", "role": "devops-инженер"}})

    with __import__("pytest").raises(Exception):
        _call("task.get", {"key": created["key"], "board": "DEMO"})


def test_prepare_warns_for_people_outside_living_context(tmp_path, monkeypatch) -> None:
    _layout(tmp_path, monkeypatch)

    _, prepared = _call(
        "task.prepare",
        {
            "draft": {
                "title": "Сделать X",
                "role": "devops-инженер",
                "assignee": "maria",
                "observers": ["Олег"],
            }
        },
    )

    assert prepared["warnings"] == [
        "observer не найден в living_context.available_assignees: Олег. "
        "Выбери наблюдателя из living_context или убери его из observers."
    ]


def test_prepare_surfaces_knowledge_gate_warnings(tmp_path, monkeypatch) -> None:
    _layout(tmp_path, monkeypatch)

    _, prepared = _call(
        "task.prepare",
        {
            "draft": {
                "title": "Спроектировать кабинет",
                "role": "devops-инженер",
                "context": r"Исходник лежит в C:\tmp\notes.md",
                "context_files": [{"path": "domains/missing.md"}],
            }
        },
    )

    assert prepared["knowledge_gate"]["context_files"] == [
        {
            "path": "domains/missing.md",
            "reason": None,
            "valid": True,
            "exists": False,
        }
    ]
    assert any("context_files не найден" in warning for warning in prepared["warnings"])
    assert any("локальные/внешние пути" in warning for warning in prepared["warnings"])


def test_create_rejects_unknown_tag(tmp_path, monkeypatch) -> None:
    _layout(tmp_path, monkeypatch)
    with __import__("pytest").raises(Exception):
        _call("task.create", {"draft": {"title": "bad", "role": "devops-инженер", "tags": ["nope"]}})


def test_create_rejects_missing_context_file(tmp_path, monkeypatch) -> None:
    _layout(tmp_path, monkeypatch)
    with __import__("pytest").raises(Exception):
        _call(
            "task.create",
            {"draft": {"title": "bad", "role": "devops-инженер", "context_files": [{"path": "domains/missing.md"}]}},
        )


def test_update_rejects_external_context_file_path(tmp_path, monkeypatch) -> None:
    _layout(tmp_path, monkeypatch)
    _, task = _call("task.create", {"draft": {"title": "A", "role": "devops-инженер"}})
    with __import__("pytest").raises(Exception):
        _call(
            "task.update",
            {"key": task["key"], "patch": {"context_files": [{"path": "../notes.md"}]}},
        )


def test_create_rejects_non_reusable_context_file_path(tmp_path, monkeypatch) -> None:
    _layout(tmp_path, monkeypatch)
    with __import__("pytest").raises(Exception):
        _call(
            "task.create",
            {
                "draft": {
                    "title": "bad",
                    "role": "devops-инженер",
                    "context_files": [{"path": "core/workflows/create-task.md"}],
                }
            },
        )


def test_set_status_and_comment_and_link(tmp_path, monkeypatch) -> None:
    _layout(tmp_path, monkeypatch)
    _, a = _call("task.create", {"draft": {"title": "A", "role": "devops-инженер"}})
    _, b = _call("task.create", {"draft": {"title": "B", "role": "devops-инженер"}})

    _, progressed = _call("task.set_status", {"key": a["key"], "target": "in_progress"})
    assert progressed["status"] == "in_progress"

    _, commented = _call("task.comment", {"key": a["key"], "text": "заметка"})
    assert "заметка" in commented["sections"]["Комментарии"]

    _, linked = _call(
        "task.link",
        {"source_key": a["key"], "target_key": b["key"], "relation": "relates", "reason": "r"},
    )
    assert linked["links"][0]["to"] == f"[[{b['key']}]]"


def test_update_append_sections_keeps_existing_text(tmp_path, monkeypatch) -> None:
    _layout(tmp_path, monkeypatch)
    _, task = _call(
        "task.create",
        {"draft": {"title": "A", "role": "devops-инженер", "context": "Исходный контекст."}},
    )

    _, updated = _call(
        "task.update",
        {"key": task["key"], "patch": {"append_sections": {"Контекст": "### Наследование\n\nТезис 1."}}},
    )
    assert updated["sections"]["Контекст"] == "Исходный контекст.\n\n### Наследование\n\nТезис 1."

    _, again = _call(
        "task.update",
        {"key": task["key"], "patch": {"append_sections": {"Итог": "Сделано."}}},
    )
    assert again["sections"]["Итог"] == "Сделано."
    assert again["sections"]["Контекст"].startswith("Исходный контекст.")

    _, replaced = _call("task.update", {"key": task["key"], "patch": {"sections": {"Итог": "Заново."}}})
    assert replaced["sections"]["Итог"] == "Заново."


def test_context_build_loads_files_and_links(tmp_path, monkeypatch) -> None:
    _layout(tmp_path, monkeypatch)
    _, a = _call(
        "task.create",
        {"draft": {"title": "A", "role": "devops-инженер", "context_files": [{"path": "domains/x.md"}]}},
    )
    _, b = _call("task.create", {"draft": {"title": "B", "role": "devops-инженер"}})
    _call("task.link", {"source_key": a["key"], "target_key": b["key"], "relation": "relates"})

    _, ctx = _call("context.build", {"key": a["key"]})
    assert ctx["role_contract"]["role"] == "devops-инженер"
    assert ctx["role_contract"]["path"] == "roles/devops-agent.md"
    assert "Договор роли." in ctx["role_contract"]["text"]
    assert ctx["context_files"][0]["loaded"] is True
    assert "Знание." in ctx["context_files"][0]["text"]
    assert ctx["links"][0]["to"] == b["key"]
    assert ctx["links"][0]["summary"]["title"] == "B"
    assert ctx["incoming_links"] == []
    assert ctx["project_map"] is None
    assert any("Карты проекта нет" in w for w in ctx["warnings"])

    knowledge_root = tmp_path / "agent-knowledge"
    (knowledge_root / "domains" / "project").mkdir(parents=True, exist_ok=True)
    (knowledge_root / "domains" / "project" / "INDEX.md").write_text(
        "# Карта проекта\n\nСтадия: прототип.", encoding="utf-8"
    )
    _, ctx = _call("context.build", {"key": a["key"]})
    assert ctx["project_map"]["path"] == "domains/project/INDEX.md"
    assert "прототип" in ctx["project_map"]["text"]
    assert ctx["project_map"]["gaps"] == []
    assert any("Ресурсов проекта нет" in warning for warning in ctx["warnings"])

    # Пробелы карты и ресурс: напоминание о карте есть, о ресурсах — нет.
    (knowledge_root / "domains" / "project" / "INDEX.md").write_text(
        "# Карта проекта\n\n## Что это\n\n> не заполнено — что делаем и для кого.\n", encoding="utf-8"
    )
    resources = knowledge_root / "domains" / "project" / "resources"
    resources.mkdir()
    (resources / "prod.md").write_text(
        '---\nactions:\n  - {"action": "выкатка", "reach": "users", "reversibility": "costly", "commands": []}\n'
        "---\n\n# Прод\n",
        encoding="utf-8",
    )
    _, ctx = _call("context.build", {"key": a["key"]})
    assert ctx["project_map"]["gaps"] == ["Что это: что делаем и для кого."]
    assert any("не заполнено: Что это" in warning for warning in ctx["warnings"])
    assert not any("Ресурсов проекта нет" in warning for warning in ctx["warnings"])
    assert ctx["task_resources"] == []

    # Ресурс карточки приходит с решением по таблице риска.
    _, preview = _call(
        "task.prepare", {"draft": {"title": "C", "role": "devops-инженер", "resources": ["prod: выкатка"]}}
    )
    assert "Ресурсы: prod: выкатка (deny)" in preview["preview"]
    assert preview["living_context"]["valid_resources"] == {"prod": {"выкатка": "deny"}}
    _call("task.update", {"key": a["key"], "patch": {"resources": ["prod: выкатка"]}})
    _, ctx = _call("context.build", {"key": a["key"]})
    assert ctx["task_resources"] == [{"resource": "prod", "action": "выкатка", "decision": "deny"}]

    _, declined = _call("task.set_status", {"key": a["key"], "target": "closed", "resolution": "declined"})
    assert declined["resolution"] == "declined"


def test_link_read_policy_survives_write_and_reverse_side_is_visible(tmp_path, monkeypatch) -> None:
    _layout(tmp_path, monkeypatch)
    _, old = _call("task.create", {"draft": {"title": "Старое решение", "role": "devops-инженер"}})
    _, new = _call("task.create", {"draft": {"title": "Новое решение", "role": "devops-инженер"}})
    _call(
        "task.link",
        {
            "source_key": new["key"],
            "target_key": old["key"],
            "relation": "revises",
            "reason": "меняем схему",
            "read_policy": "required",
        },
    )

    _, ctx_new = _call("context.build", {"key": new["key"]})
    assert ctx_new["links"][0]["type"] == "revises"
    assert ctx_new["links"][0]["read_policy"] == "required"
    assert ctx_new["links"][0]["reason"] == "меняем схему"

    _, ctx_old = _call("context.build", {"key": old["key"]})
    assert ctx_old["incoming_links"] == [
        {
            "from": new["key"],
            "type": "revises",
            "reason": "меняем схему",
            "summary": {"title": "Новое решение", "status": "open", "sprint": ctx_new["task"]["sprint"]},
        }
    ]

    with __import__("pytest").raises(Exception, match="read_policy"):
        _call(
            "task.link",
            {"source_key": new["key"], "target_key": old["key"], "relation": "relates", "read_policy": "always"},
        )


def test_update_rejects_missing_or_unknown_role(tmp_path, monkeypatch) -> None:
    _layout(tmp_path, monkeypatch)
    _, task = _call(
        "task.create",
        {"draft": {"title": "A", "role": "devops-инженер"}},
    )

    with __import__("pytest").raises(Exception):
        _call("task.update", {"key": task["key"], "patch": {"role": None}})
    with __import__("pytest").raises(Exception):
        _call("task.update", {"key": task["key"], "patch": {"role": "архитектор"}})


def test_task_inspect_returns_compact_triage_view(tmp_path, monkeypatch) -> None:
    _layout(tmp_path, monkeypatch)
    _, a = _call(
        "task.create",
        {
            "draft": {
                "title": "A",
                "role": "devops-инженер",
                "description": "Короткое описание задачи.",
                "context": "Почему задача появилась.",
                "expected_result": "Понятный результат.",
                "acceptance_criteria": ["one", "two", "three", "four"],
                "context_files": [{"path": "domains/x.md", "reason": "нужно"}],
            }
        },
    )
    _, b = _call("task.create", {"draft": {"title": "B", "role": "devops-инженер"}})
    _call("task.link", {"source_key": a["key"], "target_key": b["key"], "relation": "relates"})
    _call("task.comment", {"key": a["key"], "text": "первая заметка"})
    _call("task.comment", {"key": a["key"], "text": "вторая заметка"})

    _, inspected = _call("task.inspect", {"key": a["key"]})

    assert inspected["key"] == a["key"]
    assert inspected["sections_preview"]["Описание"]["text"] == "Короткое описание задачи."
    assert inspected["sections_preview"]["Контекст"]["text"] == "Почему задача появилась."
    assert inspected["sections_preview"]["Ожидаемый результат"]["text"] == "Понятный результат."
    assert "acceptance_criteria" not in inspected
    assert "links" not in inspected
    assert "context_files" not in inspected
    assert "comments" not in inspected



def test_check_cards_reports_catalog_and_link_errors(tmp_path, monkeypatch) -> None:
    from git_context_mcp.git_tasks.check import check_cards

    project_root = _layout(tmp_path, monkeypatch)
    _, good = _call("task.create", {"draft": {"title": "Хорошая", "role": "devops-инженер"}})
    report = check_cards(project_root, only_changed=False)
    assert report.checked == 1 and report.errors == []

    path = Path(good["path"])
    text = path.read_text(encoding="utf-8")
    text = text.replace("role: devops-инженер", "role: кто-то\nresources:\n- нет-такого: что-то")
    text = text.replace("## Описание", "## Связи\n\n- [[DEMO-999]] relates\n\n## Описание")
    path.write_text(text, encoding="utf-8")

    report = check_cards(project_root, only_changed=False)
    joined = "\n".join(report.errors)
    assert "кто-то" in joined
    assert "ресурса 'нет-такого' нет" in joined
    assert "DEMO-999" in joined


def test_check_cards_sees_staged_cards_before_first_commit(tmp_path, monkeypatch) -> None:
    import subprocess

    from git_context_mcp.git_tasks.check import changed_task_files

    project_root = _layout(tmp_path, monkeypatch)
    _, card = _call("task.create", {"draft": {"title": "Первая", "role": "devops-инженер"}})
    workspace = Path(card["path"]).parents[3]
    subprocess.run(["git", "-C", str(workspace), "init", "-q"], check=True)
    subprocess.run(["git", "-C", str(workspace), "add", "-A"], check=True)
    assert Path(card["path"]).resolve() in changed_task_files(workspace)


def test_key_is_above_max_existing_even_with_stale_counter(tmp_path, monkeypatch) -> None:
    project_root = _layout(tmp_path, monkeypatch)
    _, first = _call("task.create", {"draft": {"title": "Первая", "role": "devops-инженер"}})
    _, second = _call("task.create", {"draft": {"title": "Вторая", "role": "devops-инженер"}})
    import re

    first_number = int(first["key"].rsplit("-", 1)[1])
    second_number = int(second["key"].rsplit("-", 1)[1])
    Path(first["path"]).unlink()
    meta = Path(second["path"]).parents[1] / "_meta.yaml"
    text = meta.read_text(encoding="utf-8")
    meta.write_text(re.sub(r"next_task_number: \d+", f"next_task_number: {first_number}", text), encoding="utf-8")
    _, third = _call("task.create", {"draft": {"title": "Третья", "role": "devops-инженер"}})
    assert int(third["key"].rsplit("-", 1)[1]) == second_number + 1


def test_workspace_inside_git_repo_is_accepted(tmp_path, monkeypatch) -> None:
    import pytest

    _layout(tmp_path, monkeypatch)
    knowledge_root = tmp_path / "agent-knowledge"
    (knowledge_root / ".git").rmdir()
    (tmp_path / ".git").mkdir()
    _, card = _call("task.create", {"draft": {"title": "Вложенная", "role": "devops-инженер"}})
    _, got = _call("task.get", {"key": card["key"]})
    assert got["title"] == "Вложенная"

    (tmp_path / ".git").rmdir()
    with pytest.raises(Exception, match="not inside a Git repository"):
        _call("task.get", {"key": card["key"]})


def test_check_cards_sees_changed_cards_in_nested_workspace(tmp_path, monkeypatch) -> None:
    import subprocess

    from git_context_mcp.git_tasks.check import changed_task_files

    _layout(tmp_path, monkeypatch)
    knowledge_root = tmp_path / "agent-knowledge"
    (knowledge_root / ".git").rmdir()
    subprocess.run(["git", "-C", str(tmp_path), "init", "-q"], check=True)
    _, card = _call("task.create", {"draft": {"title": "Первая", "role": "devops-инженер"}})
    subprocess.run(["git", "-C", str(tmp_path), "add", "-A"], check=True)
    assert Path(card["path"]).resolve() in changed_task_files(knowledge_root)


def test_child_keys_board_lookup_levels_and_context(tmp_path, monkeypatch) -> None:
    from git_context_mcp.git_tasks.check import check_cards

    project_root = _layout(tmp_path, monkeypatch)
    role = "devops-инженер"
    _, parent = _call(
        "task.create",
        {
            "draft": {
                "title": "Родитель",
                "role": role,
                "description": "Цель целого.",
                "constraints": ["Общий контракт."],
            }
        },
    )
    _call("task.update", {"key": parent["key"], "patch": {"sections": {"Итог": "Решено X."}}})
    _, first = _call("task.create", {"draft": {"title": "Шаг 1", "role": role, "parent": parent["key"]}})
    _, second = _call("task.create", {"draft": {"title": "Шаг 2", "role": role, "parent": parent["key"]}})
    assert first["key"] == f"{parent['key']}.1"
    assert second["key"] == f"{parent['key']}.2"

    _, got = _call("task.get", {"key": first["key"]})
    assert got["board"] == "DEMO" and got["links"][0]["to"] == f"[[{parent['key']}]]"
    assert got["links"][0]["read_policy"] == "required"
    _, progressed = _call("task.set_status", {"key": first["key"], "target": "in_progress"})
    assert progressed["status"] == "in_progress"

    _, context = _call("context.build", {"key": first["key"]})
    assert context["parent"]["key"] == parent["key"]
    assert context["parent"]["sections"]["Описание"] == "Цель целого."
    assert "Общий контракт." in context["parent"]["sections"]["Ограничения"]
    assert context["parent"]["sections"]["Итог"] == "Решено X."
    _, top = _call("context.build", {"key": parent["key"]})
    assert top["parent"] is None

    # счётчик доски не тронут шагами
    _, nxt = _call("task.create", {"draft": {"title": "Следующая", "role": role}})
    assert nxt["key"] == f"DEMO-{int(parent['key'].split('-')[1]) + 1}"

    # третий уровень отклоняется
    try:
        _call("task.create", {"draft": {"title": "Внук", "role": role, "parent": first["key"]}})
    except Exception as exc:
        assert "Third task level" in str(exc)
    else:
        raise AssertionError("third level accepted")
    try:
        _call("task.get", {"key": f"{first['key']}.1"})
    except Exception as exc:
        assert "Unsafe task key" in str(exc)
    else:
        raise AssertionError("three-part key accepted")

    report = check_cards(project_root, only_changed=False)
    assert report.errors == []

    # шаг без связи с родителем и шаг без родителя ловит check-cards
    path = Path(first["path"])
    text = path.read_text(encoding="utf-8")
    path.write_text(
        text.replace(f"[[{parent['key']}]] relates", f"[[{nxt['key']}]] relates"), encoding="utf-8"
    )
    assert any("нет связи с родителем" in e for e in check_cards(project_root).errors)
    Path(parent["path"]).unlink()
    assert any("родитель" in e and "не найден" in e for e in check_cards(project_root).errors)
