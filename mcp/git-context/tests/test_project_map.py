import shutil
from pathlib import Path

from git_context_mcp.project_map import load_project_map, load_resources

ARTELFLOW = Path(__file__).resolve().parents[3]
EXAMPLES = ARTELFLOW / "setup" / "templates" / "examples" / "resources"


def _workspace_with_examples(tmp_path: Path) -> Path:
    folder = tmp_path / "domains" / "project" / "resources"
    folder.mkdir(parents=True)
    for path in EXAMPLES.glob("*.md"):
        if path.name != "README.md":
            shutil.copy(path, folder / path.name)
    (folder / "_draft.md").write_text("# черновик без шапки\n", encoding="utf-8")
    return tmp_path


def test_examples_load_as_resources_and_service_files_are_skipped(tmp_path: Path) -> None:
    workspace = _workspace_with_examples(tmp_path)
    resources, warnings = load_resources(workspace)

    assert warnings == []
    by_name = {item["name"]: item for item in resources}
    assert sorted(by_name) == ["auth", "client-email", "prod", "prod-db", "public-api", "test"]
    decisions = {a["action"]: a["decision"] for a in by_name["prod"]["actions"]}
    assert decisions == {
        "чтение логов и состояния": "allow",
        "перезапуск сервиса": "ask",
        "выкатка версии с теста": "deny",
    }
    deploy = by_name["prod"]["actions"][2]
    assert deploy["commands"] == ["sudo promote", "gh workflow run prod"]
    assert by_name["prod-db"]["title"] == "База прода"


def test_invalid_step_and_missing_actions_are_reported(tmp_path: Path) -> None:
    folder = tmp_path / "domains" / "project" / "resources"
    folder.mkdir(parents=True)
    (folder / "app.md").write_text(
        '---\nactions:\n  - {"action": "выкатка", "reach": "prod", "reversibility": "costly", "commands": []}\n---\n\n# Сервер\n',
        encoding="utf-8",
    )
    (folder / "db.md").write_text("# База без шапки\n", encoding="utf-8")
    resources, warnings = load_resources(tmp_path)
    by_name = {item["name"]: item for item in resources}
    assert by_name["app"]["actions"][0]["decision"] == "deny"
    assert by_name["db"]["actions"] == []
    assert any("«выкатка»: reach='prod'" in w for w in warnings)
    assert any("db.md: нет списка actions" in w for w in warnings)


def test_no_map_and_no_resources(tmp_path: Path) -> None:
    assert load_project_map(tmp_path) is None
    assert load_resources(tmp_path) == ([], [])


def test_workspace_template_map_lists_its_gaps() -> None:
    from git_context_mcp.project_map import map_gaps

    template = ARTELFLOW / "setup" / "templates" / "workspace" / "domains" / "project" / "INDEX.md"
    sections = [gap.split(":")[0] for gap in map_gaps(template.read_text(encoding="utf-8"))]
    assert sections == ["Что это", "Стадия", "Код", "Как код доходит до пользователей"]
