import json

import pytest

from git_context_mcp.errors import ConfigurationError
from git_context_mcp.executors import load_registry, select_executors

MODELS = {
    "tiers": {"strong": "s", "medium": "m", "cheap": "c"},
    "needs": {"executor": ["code"], "researcher": ["web"]},
}
PLATFORM = {"strong": "opus", "medium": "sonnet", "cheap": "haiku"}


def entry(tier, pool, can=("code", "web"), runner="claude"):
    return {"runner": runner, "model": "m", "tier": tier, "pool": pool, "can": list(can)}


REGISTRY = {
    "prefer": ["codex-sub", "claude-sub"],
    "executors": {
        "b-claude": entry("medium", "claude-sub"),
        "a-claude": entry("medium", "claude-sub"),
        "codex": entry("medium", "codex-sub", ["code"], "codex"),
        "strong-one": entry("strong", "claude-sub"),
        "cheap-one": entry("cheap", "claude-sub"),
        "api-nocode": entry("medium", "api", ["web"]),
    },
}


def ids(items):
    return [item["id"] for item in items]


def test_order_tier_then_prefer_then_id() -> None:
    result = select_executors("executor", "medium", MODELS, REGISTRY, PLATFORM, None)
    assert ids(result) == ["codex", "a-claude", "b-claude", "strong-one"]


def test_cheap_tier_is_never_below_task_tier_and_includes_all_stronger() -> None:
    result = select_executors("executor", "cheap", MODELS, REGISTRY, PLATFORM, None)
    assert ids(result) == ["cheap-one", "codex", "a-claude", "b-claude", "strong-one"]


def test_can_must_cover_needs() -> None:
    assert "api-nocode" not in ids(select_executors("executor", "medium", MODELS, REGISTRY, PLATFORM, None))
    researchers = select_executors("researcher", "medium", MODELS, REGISTRY, PLATFORM, None)
    assert "codex" not in ids(researchers) and "api-nocode" in ids(researchers)


def test_executor_pools_filter() -> None:
    result = select_executors("executor", "medium", MODELS, REGISTRY, PLATFORM, ["claude-sub"])
    assert ids(result) == ["a-claude", "b-claude", "strong-one"]
    assert select_executors("executor", "medium", MODELS, REGISTRY, PLATFORM, []) == []


def test_no_registry_uses_platform_models() -> None:
    result = select_executors("executor", "medium", MODELS, None, PLATFORM, None)
    assert [(i["id"], i["model"], i["pool"], i["runner"]) for i in result] == [
        ("claude-medium", "sonnet", "claude-sub", "claude"),
        ("claude-strong", "opus", "claude-sub", "claude"),
    ]
    assert select_executors("executor", "medium", MODELS, None, PLATFORM, ["codex-sub"]) == []


def test_no_registry_skips_tiers_without_a_model() -> None:
    result = select_executors("executor", "medium", MODELS, None, {"strong": "opus"}, None)
    assert ids(result) == ["claude-strong"]


def test_failed_check_removes_candidate_and_effort_is_passed() -> None:
    registry = {"prefer": [], "executors": {**REGISTRY["executors"], "codex": {**REGISTRY["executors"]["codex"], "effort": "high"}}}
    result = select_executors("executor", "medium", MODELS, registry, PLATFORM, None, {"codex": False, "a-claude": True})
    assert "codex" not in ids(result)
    assert {i["id"]: i["check"] for i in result}["a-claude"] == "passed"
    assert {i["id"]: i["check"] for i in result}["b-claude"] == "unchecked"
    result = select_executors("executor", "medium", MODELS, registry, PLATFORM, None, {})
    assert [i["effort"] for i in result if i["id"] == "codex"] == ["high"]
    # без реестра проверка тоже действует
    result = select_executors("executor", "medium", MODELS, None, PLATFORM, None, {"claude-medium": False})
    assert ids(result) == ["claude-strong"]


def test_unknown_or_session_tier_gives_nothing() -> None:
    assert select_executors("executor", "session", MODELS, None, PLATFORM, None) == []
    assert select_executors("executor", None, MODELS, None, PLATFORM, None) == []


def test_registry_missing_and_broken(tmp_path) -> None:
    path = tmp_path / "executors.json"
    assert load_registry(path) is None
    path.write_text("{oops", encoding="utf-8")
    with pytest.raises(ConfigurationError, match="executors.json"):
        load_registry(path)
    path.write_text(json.dumps({"executors": {"x": {"runner": "magic", "model": "m", "tier": "medium", "pool": "p"}}}), encoding="utf-8")
    assert load_registry(path) is not None  # без списка обвязок имя не проверяется
    with pytest.raises(ConfigurationError, match="executors.json.*runner.*magic"):
        load_registry(path, {"claude", "codex"})
    path.write_text(json.dumps({"executors": {"x": {"runner": "claude-subagent", "model": "m", "tier": "medium", "pool": "p"}}}), encoding="utf-8")
    with pytest.raises(ConfigurationError, match="claude-subagent"):
        load_registry(path, {"claude", "codex"})
    path.write_text(json.dumps({"executors": {"x": {"runner": "claude", "model": "m", "tier": "medium", "pool": "p", "effort": 3}}}), encoding="utf-8")
    with pytest.raises(ConfigurationError, match="effort"):
        load_registry(path)
    path.write_text(json.dumps(REGISTRY), encoding="utf-8")
    assert set(load_registry(path)["executors"]) == set(REGISTRY["executors"])


def test_context_build_uses_packaged_models_then_claude_manifest(tmp_path, monkeypatch) -> None:
    from test_git_task_tools import _call, _layout

    _layout(tmp_path, monkeypatch)
    artelflow = tmp_path / "artelflow"
    models = artelflow / "core" / "catalogs" / "models.json"
    models.write_text(json.dumps({**MODELS, "roles": {"devops-инженер": "medium"}}), encoding="utf-8")
    _, task = _call("task.create", {"draft": {"title": "T", "role": "devops-инженер"}})

    context_args = {"key": task["key"]}
    _, built = _call("context.build", context_args)
    assert built["executors"] == []
    assert any("platform-models.json" in warning and "manifest.json" in warning for warning in built["warnings"])

    manifest = artelflow / "adapters" / "claude" / "manifest.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(json.dumps({"models": PLATFORM}), encoding="utf-8")
    _, built = _call("context.build", context_args)
    assert ids(built["executors"]) == ["claude-medium", "claude-strong"]
    assert [item["model"] for item in built["executors"]] == ["sonnet", "opus"]
    assert not any("platform-models.json" in warning for warning in built["warnings"])

    packaged = models.with_name("platform-models.json")
    packaged.write_text(json.dumps({**PLATFORM, "medium": "packaged-sonnet"}), encoding="utf-8")
    _, built = _call("context.build", context_args)
    assert ids(built["executors"]) == ["claude-medium", "claude-strong"]
    assert [item["model"] for item in built["executors"]] == ["packaged-sonnet", "opus"]


def test_context_build_returns_registry_executors(tmp_path, monkeypatch) -> None:
    from test_git_task_tools import _call, _layout

    _layout(tmp_path, monkeypatch)
    models = tmp_path / "artelflow" / "core" / "catalogs" / "models.json"
    models.write_text(json.dumps({**MODELS, "roles": {"devops-инженер": "medium"}}), encoding="utf-8")
    _, task = _call("task.create", {"draft": {"title": "T", "role": "devops-инженер"}})

    local = tmp_path / "artelflow" / "local"
    local.mkdir()
    for runner in ("claude", "codex"):
        (tmp_path / "artelflow" / "adapters" / runner).mkdir(parents=True)
        (tmp_path / "artelflow" / "adapters" / runner / "runner.json").write_text("{}", encoding="utf-8")
    (local / "executors.json").write_text(json.dumps(REGISTRY), encoding="utf-8")
    _, built = _call("context.build", {"key": task["key"]})
    assert ids(built["executors"])[0] == "codex"
    assert not any("platform-models.json" in warning for warning in built["warnings"])

    (local / "runs").mkdir()
    (local / "runs" / "check-codex.json").write_text(json.dumps({"passed": False}), encoding="utf-8")
    _, built = _call("context.build", {"key": task["key"]})
    assert "codex" not in ids(built["executors"])
    (local / "runs" / "check-codex.json").unlink()

    (local / "executors.json").write_text("{", encoding="utf-8")
    with pytest.raises(Exception, match="executors.json"):
        _call("context.build", {"key": task["key"]})
