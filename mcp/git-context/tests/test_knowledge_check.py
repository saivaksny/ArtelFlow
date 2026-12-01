import shutil
from pathlib import Path

from git_context_mcp.knowledge_check import check_knowledge

ARTELFLOW = Path(__file__).resolve().parents[3]
TEMPLATE = ARTELFLOW / "setup" / "templates" / "workspace"


def test_fresh_workspace_is_clean(tmp_path: Path) -> None:
    shutil.copytree(TEMPLATE, tmp_path / "ws")
    report = check_knowledge(tmp_path / "ws")
    assert report.errors == []
    assert report.warnings == []
    assert report.checked >= 3


def test_broken_link_orphan_bad_resource_and_part_without_component(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    shutil.copytree(TEMPLATE, ws)
    domains = ws / "domains"
    (domains / "api").mkdir()
    (domains / "api" / "INDEX.md").write_text(
        "# API\n\nЗависит от [[domains/db/INDEX|базы]]. Пример в коде: `[[не-ссылка]]`.\n", encoding="utf-8"
    )
    (domains / "project" / "resources" / "prod.md").write_text(
        '---\nactions:\n  - {"action": "выкатка", "reach": "всем", "reversibility": "costly", "commands": []}\n---\n\n# Прод\n',
        encoding="utf-8",
    )
    report = check_knowledge(ws)
    assert "domains/api/INDEX.md: ссылка [[domains/db/INDEX]] никуда не ведёт" in report.errors
    assert any("«выкатка»: reach='всем'" in e for e in report.errors)
    assert not any("не-ссылка" in e for e in report.errors)
    assert "domains/api/INDEX.md: на файл никто не ссылается — сошлись из карты или узла части" in report.warnings
    assert any(w.startswith("domains/project/resources/prod.md: на файл никто") for w in report.warnings)
    assert "domains/api/: нет компонента с таким именем в domains/project/values.yaml" in report.warnings

    # Компонент, ссылка из карты и существующая цель снимают всё.
    (domains / "project" / "values.yaml").write_text(
        'components:\n  - value: "API"\n    description: "Сервер."\ntags: []\n', encoding="utf-8"
    )
    (domains / "db").mkdir()
    (domains / "db" / "INDEX.md").write_text("# База\n\nИспользуется в [[domains/api/INDEX|API]].\n", encoding="utf-8")
    project_map = domains / "project" / "INDEX.md"
    project_map.write_text(
        project_map.read_text(encoding="utf-8") + "\n- [[domains/api/INDEX|API]] — [[prod]]\n", encoding="utf-8"
    )
    (domains / "project" / "resources" / "prod.md").write_text(
        '---\nactions:\n  - {"action": "выкатка", "reach": "users", "reversibility": "costly", "commands": []}\n---\n\n# Прод\n',
        encoding="utf-8",
    )
    report = check_knowledge(ws)
    assert report.errors == []
    assert report.warnings == ["domains/db/: нет компонента с таким именем в domains/project/values.yaml"]
