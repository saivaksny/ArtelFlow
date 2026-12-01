import json
from pathlib import Path

import pytest

from git_context_mcp.errors import ConfigurationError
from git_context_mcp.paths import workspace_path


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for name in ("ARTELFLOW_WORKSPACE", "ARTELFLOW_PROJECT", "CLAUDE_PROJECT_DIR"):
        monkeypatch.delenv(name, raising=False)


def test_marker_found_from_nested_project_dir(tmp_path: Path, monkeypatch) -> None:
    project = tmp_path / "app"
    (project / "src" / "deep").mkdir(parents=True)
    (tmp_path / "app-knowledge").mkdir()
    (project / ".artelflow.json").write_text(json.dumps({"workspace": "../app-knowledge"}), encoding="utf-8")
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(project / "src" / "deep"))
    assert workspace_path(tmp_path / "artelflow" / "mcp" / "git-context") == (tmp_path / "app-knowledge").resolve()


def test_env_wins_over_marker(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / ".artelflow.json").write_text(json.dumps({"workspace": "a"}), encoding="utf-8")
    monkeypatch.setenv("ARTELFLOW_PROJECT", str(tmp_path))
    monkeypatch.setenv("ARTELFLOW_WORKSPACE", str(tmp_path / "b"))
    assert workspace_path(tmp_path / "artelflow" / "mcp" / "git-context") == (tmp_path / "b").resolve()


def test_no_marker_falls_back_to_artelflow(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("ARTELFLOW_PROJECT", str(tmp_path))
    assert workspace_path(tmp_path / "artelflow" / "mcp" / "git-context") == (tmp_path / "artelflow").resolve()


def test_bad_marker_is_reported(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / ".artelflow.json").write_text("{}", encoding="utf-8")
    monkeypatch.setenv("ARTELFLOW_PROJECT", str(tmp_path))
    with pytest.raises(ConfigurationError, match="workspace"):
        workspace_path(tmp_path / "artelflow" / "mcp" / "git-context")
