import json
from pathlib import Path

from git_context_mcp.git_tasks import GitTaskStore, build_index, write_index


ALLOWED = {"components": ["Agent/MCP", "Backend"], "tags": ["mvp", "tech-debt"]}


def _make_board(tmp_path: Path) -> GitTaskStore:
    board_root = tmp_path / "boards" / "DEMO"
    board_root.mkdir(parents=True)
    (board_root / "_meta.yaml").write_text(
        "board: DEMO\n"
        "current_sprint: Спринт 1\n"
        "sprints:\n"
        "  - name: Спринт 1\n"
        "    status: active\n"
        "statuses: [open, in_progress, need_info, closed]\n",
        encoding="utf-8",
    )
    return GitTaskStore(board_root)


def test_build_index_groups_and_adjacency(tmp_path: Path) -> None:
    store = _make_board(tmp_path)
    a = store.create(
        {"title": "A", "priority": "high", "sprint": "Спринт 1", "components": ["Agent/MCP"], "tags": ["mvp"]},
        allowed=ALLOWED,
    )
    b = store.create({"title": "B", "sprint": None, "tags": ["tech-debt"]}, allowed=ALLOWED)
    store.add_link(a.key, {"to": "[[" + b.key + "]]", "type": "relates"})
    store.set_status(b.key, "in_progress")

    index = build_index(store)
    assert index["board"] == "DEMO"
    assert index["count"] == 2
    assert a.key in index["by_sprint"]["Спринт 1"]
    assert b.key in index["by_sprint"]["__backlog__"]
    assert b.key in index["by_status"]["in_progress"]
    assert a.key in index["by_component"]["Agent/MCP"]
    assert index["adjacency"][a.key] == [{"to": b.key, "type": "relates"}]
    assert index["tasks"][a.key]["priority"] == "high"
    assert index["tasks"][b.key]["priority"] == "normal"


def test_write_index_creates_json(tmp_path: Path) -> None:
    store = _make_board(tmp_path)
    store.create({"title": "A"}, allowed=ALLOWED)
    index_path = tmp_path / ".index" / "index.json"
    write_index(store, index_path)
    data = json.loads(index_path.read_text(encoding="utf-8"))
    assert data["count"] == 1
    assert data["board"] == "DEMO"
