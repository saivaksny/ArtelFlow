import json
import os
import subprocess
import sys
from pathlib import Path

ARTELFLOW = Path(__file__).resolve().parents[2]
DETECT = ARTELFLOW / "setup" / "detect.py"
INIT = ARTELFLOW / "setup" / "init_workspace.py"


def run(script: Path, *args: str, user: str | None = "Мария Пример") -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("ARTELFLOW_", "GIT_"))}
    # Имя автора git задаём через окружение, глобальный конфиг машины не трогаем.
    env["GIT_CONFIG_GLOBAL"] = os.devnull
    if user:
        env.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="user.name", GIT_CONFIG_VALUE_0=user)
    return subprocess.run([sys.executable, str(script), *args], capture_output=True, text=True, encoding="utf-8", env=env)


def make_repo(path: Path, readme: str = "# Shop\n\nМагазин запчастей.\n") -> Path:
    path.mkdir(parents=True)
    subprocess.run(["git", "-C", str(path), "init", "-q", "-b", "main"], check=True)
    (path / "README.md").write_text(readme, encoding="utf-8")
    subprocess.run(["git", "-C", str(path), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(path), "-c", "user.name=x", "-c", "user.email=x@example.com",
                    "commit", "-qm", "init"], check=True)
    return path


def draft(project: Path) -> dict:
    return json.loads((project / ".artelflow-answers.json").read_text(encoding="utf-8"))


def test_detect_drafts_minimal_answers(tmp_path: Path) -> None:
    project = tmp_path / "shop"
    make_repo(project / "api")
    out = run(DETECT, str(project))
    assert out.returncode == 0, out.stderr
    answers = draft(project)
    assert answers["tasks"] == {"where": "git", "board": "MAIN"}
    assert answers["workspace"].endswith("/shop-knowledge")
    assert answers["repos"] == [(project / "api").resolve().as_posix()]
    assert answers["team"] == [{"id": "mariya-primer", "display_name": "Мария Пример", "roles": []}]
    assert answers["language"] == "русский"
    assert answers["warnings"] == []


def test_detect_takes_repos_from_elsewhere(tmp_path: Path) -> None:
    project = tmp_path / "idea"
    project.mkdir()
    api = make_repo(tmp_path / "code" / "api", readme="# API\n\nParts catalog.\n")
    run(DETECT, str(project), "--repo", str(api), "--repo", str(tmp_path / "code" / "missing"))
    answers = draft(project)
    assert answers["repos"] == [api.resolve().as_posix()]
    assert answers["language"] == "English"
    assert any("не git-репозиторий" in w for w in answers["warnings"])


def test_detect_warns_without_git_user_and_about_artelflow_copy(tmp_path: Path) -> None:
    project = tmp_path / "idea"
    copy = project / "ArtelFlow"
    (copy / "core").mkdir(parents=True)
    (copy / "setup").mkdir()
    (copy / "core" / "AGENTS.md").write_text("x", encoding="utf-8")
    (copy / "setup" / "detect.py").write_text("x", encoding="utf-8")
    run(DETECT, str(project), user=None)
    answers = draft(project)
    assert answers["repos"] == [] and answers["team"] == []
    assert any("имя автора" in w for w in answers["warnings"])
    assert any("копия ArtelFlow" in w for w in answers["warnings"])


def test_check_lists_errors_and_writes_nothing(tmp_path: Path) -> None:
    project = tmp_path / "shop"
    make_repo(project / "api")
    run(DETECT, str(project))
    answers_path = project / ".artelflow-answers.json"
    answers = draft(project)
    answers["tasks"]["board"] = "main board"
    answers["team"] = []
    answers_path.write_text(json.dumps(answers, ensure_ascii=False), encoding="utf-8")

    out = run(INIT, str(answers_path))
    assert out.returncode == 1
    assert "tasks.board" in out.stdout and "team" in out.stdout
    assert not (tmp_path / "shop-knowledge").exists()


def test_init_deploys_skeleton_with_gaps(tmp_path: Path) -> None:
    project = tmp_path / "shop"
    make_repo(project / "api")
    run(DETECT, str(project))
    answers_path = project / ".artelflow-answers.json"
    answers = draft(project)
    answers["tasks"]["board"] = "SHOP"
    answers_path.write_text(json.dumps(answers, ensure_ascii=False), encoding="utf-8")
    assert run(INIT, "--check", str(answers_path)).stdout.strip() == "Ответы в порядке."

    out = run(INIT, str(answers_path))
    assert out.returncode == 0, out.stdout + out.stderr
    workspace = tmp_path / "shop-knowledge"
    assert (workspace / "boards" / "SHOP" / "_meta.yaml").read_text(encoding="utf-8").startswith("board: SHOP\n")
    assert not (workspace / "boards" / "MAIN").exists()
    project_map = (workspace / "domains" / "project" / "INDEX.md").read_text(encoding="utf-8")
    assert "{{" not in project_map
    assert "доска `SHOP`" in project_map
    assert "- `api` — `" in project_map
    assert "основная ветка `" not in project_map
    assert sum(line.startswith("> не заполнено") for line in project_map.splitlines()) == 4
    team = (workspace / "domains" / "project" / "team.md").read_text(encoding="utf-8")
    assert "id: mariya-primer" in team
    for folder, workspace_rel in ((project, "../shop-knowledge"), (project / "api", "../../shop-knowledge")):
        marker = json.loads((folder / ".artelflow.json").read_text(encoding="utf-8"))
        assert marker["workspace"] == workspace_rel
    assert (workspace / ".git").exists()
    assert not answers_path.exists()

    # Повтор не дублирует команду и не трогает карту.
    answers_path.write_text(json.dumps(answers, ensure_ascii=False), encoding="utf-8")
    again = run(INIT, str(answers_path))
    assert "никто, все уже были" in again.stdout
    assert "уже заполнена" in again.stdout


def test_init_with_cloud_tracker_has_no_boards(tmp_path: Path) -> None:
    project = tmp_path / "idea"
    project.mkdir()
    answers = {
        "project": {"path": project.as_posix()},
        "workspace": (tmp_path / "idea-knowledge").as_posix(),
        "tasks": {"where": "tracker", "tracker": "Яндекс Трекер"},
        "language": "русский",
        "repos": [],
        "team": [{"id": "maria", "display_name": "Мария Пример", "roles": []}],
    }
    answers_path = project / ".artelflow-answers.json"
    answers_path.write_text(json.dumps(answers, ensure_ascii=False), encoding="utf-8")
    out = run(INIT, str(answers_path))
    assert out.returncode == 0, out.stdout + out.stderr
    workspace = tmp_path / "idea-knowledge"
    assert not (workspace / "boards").exists()
    project_map = (workspace / "domains" / "project" / "INDEX.md").read_text(encoding="utf-8")
    assert "Яндекс Трекер" in project_map
    assert "Кода пока нет." in project_map


def test_init_merges_existing_obsidian_vault(tmp_path: Path) -> None:
    project = tmp_path / "notes"
    obsidian = project / ".obsidian"
    (obsidian / "plugins" / "dataview").mkdir(parents=True)
    (obsidian / "appearance.json").write_text('{"showRibbon": true}', encoding="utf-8")
    (obsidian / "community-plugins.json").write_text('["calendar"]', encoding="utf-8")
    (obsidian / "plugins" / "dataview" / "data.json").write_text(
        '{"enableDataviewJs": false, "refreshInterval": 5000}', encoding="utf-8")
    (project / ".gitignore").write_text("*.tmp\n", encoding="utf-8")
    answers = {
        "project": {"path": project.as_posix()},
        "workspace": project.as_posix(),
        "tasks": {"where": "git", "board": "NOTE"},
        "language": "русский",
        "repos": [],
        "team": [{"id": "maria", "display_name": "Мария Пример", "roles": []}],
    }
    answers_path = project / ".artelflow-answers.json"
    answers_path.write_text(json.dumps(answers, ensure_ascii=False), encoding="utf-8")
    out = run(INIT, str(answers_path))
    assert out.returncode == 0, out.stdout + out.stderr

    def read(name: str):
        return json.loads((obsidian / name).read_text(encoding="utf-8"))

    assert read("appearance.json") == {"showRibbon": True, "enabledCssSnippets": ["dashboard-wide"]}
    assert read("community-plugins.json") == ["calendar", "dataview"]
    dataview = read("plugins/dataview/data.json")
    assert dataview["enableDataviewJs"] is True and dataview["refreshInterval"] == 5000
    assert (obsidian / "plugins" / "dataview" / "main.js").exists()
    assert "дополнены настройки Obsidian" in out.stdout
    skipped = next(line for line in out.stdout.splitlines() if line.startswith("уже были"))
    assert ".gitignore" in skipped and ".obsidian" not in skipped


def test_init_keeps_newer_plugin_files(tmp_path: Path) -> None:
    project = tmp_path / "vault"
    dataview = project / ".obsidian" / "plugins" / "dataview"
    dataview.mkdir(parents=True)
    (dataview / "manifest.json").write_text('{"id": "dataview", "version": "9.9.9"}', encoding="utf-8")
    (dataview / "main.js").write_text("// newer", encoding="utf-8")
    answers = {
        "project": {"path": project.as_posix()},
        "workspace": project.as_posix(),
        "tasks": {"where": "git", "board": "VAULT"},
        "language": "русский",
        "repos": [],
        "team": [{"id": "maria", "display_name": "Мария Пример", "roles": []}],
    }
    answers_path = project / ".artelflow-answers.json"
    answers_path.write_text(json.dumps(answers, ensure_ascii=False), encoding="utf-8")
    out = run(INIT, str(answers_path))
    assert out.returncode == 0, out.stdout + out.stderr
    assert json.loads((dataview / "manifest.json").read_text(encoding="utf-8"))["version"] == "9.9.9"
    assert (dataview / "main.js").read_text(encoding="utf-8") == "// newer"
    assert "plugins/dataview/main.js" not in out.stdout
