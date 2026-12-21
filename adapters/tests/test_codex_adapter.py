import json
import sys
from pathlib import Path

ARTELFLOW = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ARTELFLOW / "adapters" / "codex"))

import install  # noqa: E402


def test_agents_block_is_added_replaced_and_removed() -> None:
    own = "# Проект\n\nСвои правила.\n"
    first = install.merged_agents(own, install.agents_block())
    assert first.startswith(own.rstrip()) and install.END in first
    again = install.merged_agents(first, install.agents_block())
    assert again == first
    changed = install.merged_agents(first, install.BEGIN + "\nновое\n" + install.END + "\n")
    assert "новое" in changed and changed.count(install.END) == 1
    assert install.merged_agents(first, None).rstrip() == own.rstrip()
    assert install.merged_agents(install.agents_block(), None) is None
    assert ".artelflow.json" in install.agents_block()
    assert "# Роль: ведущий" in install.agents_block()  # основная сессия — ведущий
    assert "Модели уровней на этой платформе" in install.agents_block() and "strong — gpt-6.3-astra" in install.agents_block()
    assert "adapters/run.py" in install.agents_block()  # субагентов у Codex нет
    assert "ARTELFLOW_AGENT" in install.agents_block()  # процесс-агент не ведущий
    tiers = json.loads((ARTELFLOW / "core" / "catalogs" / "models.json").read_text(encoding="utf-8"))["tiers"]
    assert set(json.loads(install.MODELS.read_text(encoding="utf-8"))) == set(tiers)


def test_block_goes_to_global_agents_and_leaves_project(tmp_path) -> None:
    project, home = tmp_path / "app", tmp_path / "codex"
    project.mkdir()
    (project / "AGENTS.md").write_text("# Проект\n\n" + install.agents_block(), encoding="utf-8")
    changes = install.plan(project, home, tmp_path / "skills", remove=False)
    assert install.END in changes[home / "AGENTS.md"]
    assert changes[project / "AGENTS.md"].strip() == "# Проект"


def test_rules_from_action_commands() -> None:
    resources = [
        {"name": "prod", "path": "domains/project/resources/prod.md", "actions": [
            {"action": "выкатка", "reach": "users", "reversibility": "costly",
             "commands": ["sudo promote", "mcp__srv__run", "branch:main"]},
        ]},
        {"name": "test", "path": "domains/project/resources/test.md", "actions": [
            {"action": "перезапуск", "reach": "team", "reversibility": "reversible", "commands": ["restart-test"]},
        ]},
    ]
    text, skipped = install.rules_file(resources)
    assert 'pattern = ["sudo", "promote"]' in text and 'decision = "forbidden"' in text
    assert "restart-test" not in text
    assert {rule["kind"] for rule in skipped} == {"tool", "branch"}


def test_skills_use_absolute_core_paths() -> None:
    files = install.skills()
    create = files[Path("artelflow-create-task") / "SKILL.md"]
    assert create.startswith("---\nname: create-task")
    assert (ARTELFLOW / "core").as_posix() + "/catalogs/" in create
