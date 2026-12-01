from pathlib import Path

import pytest

from git_context_mcp.catalog_values import (
    find_unknown,
    load_allowed_values,
    load_role_contracts,
)
from git_context_mcp.errors import ConfigurationError


def _write_values(tmp_path: Path) -> Path:
    path = tmp_path / "values.yaml"
    path.write_text(
        "components:\n"
        "  - value: Agent/MCP\n"
        "    description: d\n"
        "  - value: Backend\n"
        "    description: d\n"
        "tags:\n"
        "  - value: MVP\n"
        "    description: d\n",
        encoding="utf-8",
    )
    return path


def test_load_allowed_values(tmp_path: Path) -> None:
    allowed = load_allowed_values(_write_values(tmp_path))
    assert allowed["components"] == ["Agent/MCP", "Backend"]
    assert allowed["tags"] == ["MVP"]


def test_load_allowed_values_missing(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError):
        load_allowed_values(tmp_path / "nope.yaml")


def test_find_unknown() -> None:
    assert find_unknown(["MVP", "vin", "catalog"], ["MVP", "техдолг"]) == ["vin", "catalog"]
    assert find_unknown(["MVP"], ["MVP"]) == []


def test_load_role_contracts(tmp_path: Path) -> None:
    path = tmp_path / "task-catalog.yaml"
    path.write_text(
        "fields:\n"
        "  role:\n"
        "    allowed_values:\n"
        "      - value: аналитик\n"
        "        contract: roles/analyst-agent.md\n",
        encoding="utf-8",
    )

    assert load_role_contracts(path) == {
        "аналитик": "roles/analyst-agent.md"
    }


def test_project_data_missing_in_workspace_means_empty(tmp_path: Path, monkeypatch) -> None:
    from git_context_mcp.catalog_values import load_allowed_values_from_layout
    from git_context_mcp.team_roster import load_team_roster_from_layout

    monkeypatch.setenv("ARTELFLOW_WORKSPACE", str(tmp_path))
    project_root = tmp_path / "artelflow" / "mcp" / "git-context"
    assert load_allowed_values_from_layout(project_root) == {"components": [], "tags": []}
    assert load_team_roster_from_layout(project_root) == []


def test_workspace_template_and_examples_load(tmp_path: Path) -> None:
    from git_context_mcp.team_roster import load_team_roster

    artelflow = Path(__file__).resolve().parents[3]
    template = artelflow / "setup" / "templates" / "workspace" / "domains" / "project"
    examples = artelflow / "setup" / "templates" / "examples"
    assert load_allowed_values(template / "values.yaml") == {"components": [], "tags": []}
    assert load_team_roster(template / "team.md") == []
    assert [m["id"] for m in load_team_roster(examples / "team.md")] == ["maria", "oleg", "tracker-bot"]
    assert "API" in load_allowed_values(examples / "values.yaml")["components"]
