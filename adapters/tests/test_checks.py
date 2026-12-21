import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ARTELFLOW = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ARTELFLOW / "core" / "checks"))
sys.path.insert(0, str(ARTELFLOW / "adapters" / "claude"))

import permissions  # noqa: E402
from risk import decision, guarded_rules, load_resources  # noqa: E402

EXAMPLES = ARTELFLOW / "setup" / "templates" / "examples" / "resources"


@pytest.fixture()
def workspace(tmp_path: Path) -> Path:
    folder = tmp_path / "ws" / "domains" / "project" / "resources"
    folder.mkdir(parents=True)
    for path in EXAMPLES.glob("*.md"):
        if path.name != "README.md":
            shutil.copy(path, folder / path.name)
    (folder / "app.md").write_text(
        "---\nactions:\n"
        '  - {"action": "влитие в main", "reach": "users", "reversibility": "reversible", "commands": ["branch:main"]}\n'
        "---\n\n# app\n",
        encoding="utf-8",
    )
    (folder / "server.md").write_text(
        "---\nactions:\n"
        '  - {"action": "команда на сервере", "reach": "users", "reversibility": "reversible", '
        '"commands": ["mcp__prod__execute_sudo_command"]}\n'
        "  - {сломанная строка}\n"
        "---\n\n# server\n",
        encoding="utf-8",
    )
    return tmp_path / "ws"


@pytest.mark.parametrize(
    ("reach", "reversibility", "expected"),
    [
        ("me", "reversible", "allow"),
        ("team", "costly", "allow"),
        ("team", "irreversible", "ask"),
        ("users", "reversible", "ask"),
        ("users", "costly", "deny"),
        ("external", "irreversible", "deny"),
        ("prod", "costly", "deny"),
        (None, None, "deny"),
    ],
)
def test_decision_follows_risk_table(reach, reversibility, expected) -> None:
    assert decision(reach, reversibility) == expected


def test_guarded_rules_come_from_actions(workspace: Path) -> None:
    resources = load_resources(workspace)
    rules = {(r["kind"], r["value"]): r["verdict"] for r in guarded_rules(resources)}
    assert rules[("command", "sudo promote")] == "deny"  # выкатка: users, costly
    assert rules[("command", "ssh prod sudo systemctl restart")] == "ask"  # перезапуск: users, reversible
    assert rules[("command", "psql prod")] == "deny"
    assert rules[("command", "mail-send")] == "deny"
    assert rules[("tool", "mcp__prod__execute_sudo_command")] == "ask"
    assert rules[("branch", "main")] == "ask"
    assert ("command", "db-test-refresh") not in rules  # team, costly — рутина
    broken = next(r for r in resources if r["name"] == "server")["actions"][1]
    assert broken["reach"] is None and decision(broken["reach"], broken["reversibility"]) == "deny"


def test_claude_permissions_keep_own_rules_and_drop_stale(workspace: Path, tmp_path: Path) -> None:
    project = tmp_path / "project"
    (project / ".claude").mkdir(parents=True)
    (project / ".claude" / "settings.json").write_text(
        json.dumps({"model": "x", "permissions": {"deny": ["Bash(rm -rf /:*)"], "allow": ["Bash(ls:*)"]}}),
        encoding="utf-8",
    )
    run = [sys.executable, str(ARTELFLOW / "adapters" / "claude" / "permissions.py"), str(project), "--workspace", str(workspace)]
    out = subprocess.run(run, capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 0, out.stderr
    assert "branch protection" in out.stdout

    settings = json.loads((project / ".claude" / "settings.json").read_text(encoding="utf-8"))
    assert settings["model"] == "x"
    assert settings["permissions"]["allow"] == ["Bash(ls:*)"]
    assert settings["permissions"]["deny"] == [
        "Bash(rm -rf /:*)", "Bash(mail-send:*)", "Bash(psql prod:*)", "Bash(sudo promote:*)", "Bash(gh workflow run prod:*)",
    ]
    assert settings["permissions"]["ask"] == ["Bash(ssh prod sudo systemctl restart:*)", "mcp__prod__execute_sudo_command"]
    assert subprocess.run([*run, "--check"], capture_output=True).returncode == 0

    (workspace / "domains" / "project" / "resources" / "prod.md").unlink()
    assert subprocess.run([*run, "--check"], capture_output=True).returncode == 1
    subprocess.run(run, capture_output=True, check=True)
    settings = json.loads((project / ".claude" / "settings.json").read_text(encoding="utf-8"))
    assert settings["permissions"]["deny"] == ["Bash(rm -rf /:*)", "Bash(mail-send:*)", "Bash(psql prod:*)"]
    assert settings["permissions"]["ask"] == ["mcp__prod__execute_sudo_command"]


def test_workspace_from_project_marker(workspace: Path, tmp_path: Path, monkeypatch) -> None:
    from risk import workspace_dir

    monkeypatch.delenv("ARTELFLOW_WORKSPACE", raising=False)
    project = tmp_path / "project"
    (project / "src").mkdir(parents=True)
    (project / ".artelflow.json").write_text(json.dumps({"workspace": "../ws"}), encoding="utf-8")
    assert workspace_dir(project / "src") == workspace.resolve()


def test_artelflow_home_from_marker_and_env(tmp_path: Path, monkeypatch) -> None:
    from risk import artelflow_home

    monkeypatch.delenv("ARTELFLOW_HOME", raising=False)
    project = tmp_path / "app"
    project.mkdir()
    assert artelflow_home(project) is None
    (project / ".artelflow.json").write_text(json.dumps({"workspace": "../ws", "artelflow": "../af"}), encoding="utf-8")
    assert artelflow_home(project) == (tmp_path / "af").resolve()
    monkeypatch.setenv("ARTELFLOW_HOME", str(tmp_path / "other"))
    assert artelflow_home(project) == (tmp_path / "other").resolve()


def test_session_hook_names_folders(tmp_path: Path) -> None:
    import os

    project = tmp_path / "app"
    project.mkdir()
    (project / ".artelflow.json").write_text(json.dumps({"workspace": "../ws", "artelflow": "../af"}), encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ARTELFLOW_")}
    env["CLAUDE_PROJECT_DIR"] = str(project)
    hook = ARTELFLOW / "adapters" / "claude" / "plugin" / "hooks" / "session_start.py"
    out = subprocess.run([sys.executable, str(hook)], capture_output=True, env=env, check=True)
    context = json.loads(out.stdout.decode("utf-8"))["hookSpecificOutput"]["additionalContext"]
    assert (tmp_path / "af").resolve().as_posix() in context
    assert (tmp_path / "ws").resolve().as_posix() in context
    assert "## Кто ты" in context  # core/AGENTS.md
    assert "# Роль: ведущий" in context  # роль ведущего приходит вместе с ним
    import build

    assert build.models_line(json.loads(build.read(build.MANIFEST))["models"]) in context  # та же строка, что у Codex
    assert "не заполнено" not in context.split("Правила ArtelFlow")[0]

    local = tmp_path / "af" / "local"
    local.mkdir(parents=True)
    (local / "executors.json").write_text(json.dumps({"prefer": ["codex-sub"], "executors": {
        "codex-m": {"runner": "codex", "model": "gpt-x", "tier": "medium", "pool": "codex-sub", "can": ["code"]}}}), encoding="utf-8")
    out = subprocess.run([sys.executable, str(hook)], capture_output=True, env=env, check=True)
    with_registry = json.loads(out.stdout.decode("utf-8"))["hookSpecificOutput"]["additionalContext"]
    assert "| codex-m | codex | gpt-x | medium | codex-sub | code |" in with_registry
    assert "Модели уровней на этой платформе" not in with_registry
    (local / "executors.json").unlink()

    project_map = tmp_path / "ws" / "domains" / "project" / "INDEX.md"
    project_map.parent.mkdir(parents=True)
    template = ARTELFLOW / "setup" / "templates" / "workspace" / "domains" / "project" / "INDEX.md"
    project_map.write_text(template.read_text(encoding="utf-8"), encoding="utf-8")
    out = subprocess.run([sys.executable, str(hook)], capture_output=True, env=env, check=True)
    places = json.loads(out.stdout.decode("utf-8"))["hookSpecificOutput"]["additionalContext"].split("Правила ArtelFlow")[0]
    assert "не заполнено: Что это, Стадия, Код, Как код доходит до пользователей" in places


def test_models_cover_roles_and_agents() -> None:
    import yaml

    models = json.loads((ARTELFLOW / "core" / "catalogs" / "models.json").read_text(encoding="utf-8"))
    catalog = yaml.safe_load((ARTELFLOW / "core" / "catalogs" / "task-catalog.yaml").read_text(encoding="utf-8"))
    roles = {item["value"] for item in catalog["fields"]["role"]["allowed_values"]}
    agents = {path.stem for path in (ARTELFLOW / "core" / "agents").glob("*.md")}
    assert set(models["roles"]) == roles
    assert set(models["agents"]) == agents
    assert set(models["roles"].values()) <= set(models["tiers"]) | {"session"}
    assert set(models["agents"].values()) <= set(models["tiers"])


def test_build_gives_agents_their_model() -> None:
    import build

    config = json.loads(build.read(build.MANIFEST))
    files = build.build(config)
    assert "\nmodel: opus\n" in files[build.PLUGIN / "agents" / "reviewer.md"]
    assert "\nmodel: sonnet\n" in files[build.PLUGIN / "agents" / "audit-checker.md"]
    assert "субагент `executor` с параметром `model`" in files[build.PLUGIN / "skills" / "hand-off" / "SKILL.md"]
    mapping = json.loads(files[build.PLUGIN / "core" / "catalogs" / "platform-models.json"])
    assert set(mapping) == set(json.loads(build.read(build.MODELS))["tiers"])
