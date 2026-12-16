import json

import pytest

from git_context_mcp.errors import GitTaskError
from git_context_mcp.git_tasks.validate import validate_model
from git_context_mcp.models import load_models, model_tier_names, resolve_model_tier
from test_git_task_tools import _call, _layout

MODELS = {
    "tiers": {"strong": "s", "medium": "m", "cheap": "c"},
    "roles": {"ведущий": "session", "devops-инженер": "medium", "аналитик": "strong", "рутина": "cheap"},
}


def test_card_field_wins_over_role_and_resources() -> None:
    tier, warning = resolve_model_tier("cheap", "аналитик", ["deny"], MODELS)
    assert tier == {"tier": "cheap", "source": "card"} and warning is None


def test_role_base_tier_without_risky_resources() -> None:
    tier, _ = resolve_model_tier(None, "devops-инженер", ["allow"], MODELS)
    assert tier == {"tier": "medium", "source": "role"}
    assert resolve_model_tier(None, "devops-инженер", [], MODELS)[0] == tier


@pytest.mark.parametrize("decision", ["ask", "deny"])
def test_ask_or_deny_raises_one_tier(decision: str) -> None:
    assert resolve_model_tier(None, "devops-инженер", ["allow", decision], MODELS)[0] == {
        "tier": "strong",
        "source": "raised",
    }
    assert resolve_model_tier(None, "рутина", [decision], MODELS)[0] == {"tier": "medium", "source": "raised"}


def test_raise_is_capped_at_strongest_tier() -> None:
    assert resolve_model_tier(None, "аналитик", ["deny"], MODELS)[0] == {"tier": "strong", "source": "role"}


def test_session_role_stays_session() -> None:
    assert resolve_model_tier(None, "ведущий", ["deny"], MODELS)[0] == {"tier": "session", "source": "role"}


def test_unknown_role_or_tier_gives_no_tier_and_warning() -> None:
    tier, warning = resolve_model_tier(None, "нет-такой", [], MODELS)
    assert tier is None and "нет-такой" in warning
    bad = {**MODELS, "roles": {"x": "ultra"}}
    tier, warning = resolve_model_tier(None, "x", [], bad)
    assert tier is None and "ultra" in warning


def test_validate_model() -> None:
    assert validate_model(None, ["strong"]) is None
    assert validate_model("strong", ["strong"]) == "strong"
    with pytest.raises(GitTaskError):
        validate_model("opus", ["strong"])
    with pytest.raises(GitTaskError):
        validate_model("strong", [])


def test_load_models(tmp_path) -> None:
    assert load_models(tmp_path) is None and model_tier_names(None) == []
    (tmp_path / "catalogs").mkdir()
    (tmp_path / "catalogs" / "models.json").write_text(json.dumps(MODELS), encoding="utf-8")
    assert model_tier_names(load_models(tmp_path)) == ["strong", "medium", "cheap"]


def _write_models(tmp_path, roles) -> None:
    path = tmp_path / "artelflow" / "core" / "catalogs" / "models.json"
    path.write_text(json.dumps({**MODELS, "roles": roles}), encoding="utf-8")


def test_model_field_in_tools_and_context_build(tmp_path, monkeypatch) -> None:
    _layout(tmp_path, monkeypatch)
    _write_models(tmp_path, {"devops-инженер": "medium"})
    draft = {"title": "T", "role": "devops-инженер"}

    # без поля: карточка как раньше, уровень — базовый уровень роли
    _, plain = _call("task.create", {"draft": draft})
    assert plain["model"] is None
    assert "model:" not in open(plain["path"], encoding="utf-8").read()
    _, ctx = _call("context.build", {"key": plain["key"]})
    assert ctx["model_tier"] == {"tier": "medium", "source": "role"}

    # поле из уровней models.json: create, update, prepare
    _, preview = _call("task.prepare", {"draft": {**draft, "model": "cheap"}})
    assert preview["model"] == "cheap" and "Модель: cheap" in preview["preview"]
    _, made = _call("task.create", {"draft": {**draft, "model": "strong"}})
    assert made["model"] == "strong"
    _, ctx = _call("context.build", {"key": made["key"]})
    assert ctx["model_tier"] == {"tier": "strong", "source": "card"}
    _, upd = _call("task.update", {"key": plain["key"], "patch": {"model": "cheap"}})
    assert upd["model"] == "cheap"
    _, upd = _call("task.update", {"key": plain["key"], "patch": {"model": None}})
    assert upd["model"] is None

    for call in (
        lambda: _call("task.create", {"draft": {**draft, "model": "opus"}}),
        lambda: _call("task.prepare", {"draft": {**draft, "model": "opus"}}),
        lambda: _call("task.update", {"key": plain["key"], "patch": {"model": "opus"}}),
    ):
        with pytest.raises(Exception, match="Unknown model tier"):
            call()


def test_context_build_raises_tier_by_resource_decision(tmp_path, monkeypatch) -> None:
    _layout(tmp_path, monkeypatch)
    _write_models(tmp_path, {"devops-инженер": "medium"})
    resources = tmp_path / "agent-knowledge" / "domains" / "project" / "resources"
    resources.mkdir()
    (resources / "prod.md").write_text(
        '---\nactions:\n  - {"action": "выкатка", "reach": "users", "reversibility": "costly", "commands": []}\n'
        "---\n\n# Прод\n",
        encoding="utf-8",
    )
    _, task = _call("task.create", {"draft": {"title": "T", "role": "devops-инженер", "resources": ["prod: выкатка"]}})
    _, ctx = _call("context.build", {"key": task["key"]})
    assert ctx["model_tier"] == {"tier": "strong", "source": "raised"}


def test_context_build_without_models_json_warns(tmp_path, monkeypatch) -> None:
    _layout(tmp_path, monkeypatch)
    (tmp_path / "artelflow" / "core" / "catalogs" / "models.json").unlink()
    _, task = _call("task.create", {"draft": {"title": "T", "role": "devops-инженер"}})
    _, ctx = _call("context.build", {"key": task["key"]})
    assert ctx["model_tier"] is None and any("models.json" in w for w in ctx["warnings"])
    with pytest.raises(Exception, match="Unknown model tier"):
        _call("task.update", {"key": task["key"], "patch": {"model": "strong"}})


def test_check_cards_validates_model(tmp_path, monkeypatch) -> None:
    from pathlib import Path

    from git_context_mcp.git_tasks.check import check_cards

    project_root = _layout(tmp_path, monkeypatch)
    _write_models(tmp_path, {"devops-инженер": "medium"})
    _, task = _call("task.create", {"draft": {"title": "T", "role": "devops-инженер", "model": "medium"}})
    assert check_cards(project_root).errors == []
    path = Path(task["path"])
    path.write_text(path.read_text(encoding="utf-8").replace("model: medium", "model: opus"), encoding="utf-8")
    assert any("Unknown model tier" in e for e in check_cards(project_root).errors)
