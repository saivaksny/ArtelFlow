import json
import sys
from pathlib import Path

import pytest

ARTELFLOW = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ARTELFLOW / "adapters"))

import run  # noqa: E402

FAKE = '''
import json, os, sys, time
prompt = sys.stdin.read()
if "SLEEP" in prompt:
    time.sleep(30)
if "LIMIT" in prompt:
    print("Error: usage limit reached", file=sys.stderr)
    sys.exit(1)
if "EMPTY" in prompt:
    print(json.dumps({"type": "done", "answer": ""}))
    sys.exit(0)
print(json.dumps({"type": "start"}))
print(json.dumps({"type": "done", "answer": "agent=" + os.environ.get("ARTELFLOW_AGENT", "") + " prompt=" + prompt.strip(),
                  "usage": {"in": 7, "out": 3}, "price": 0.5}))
'''


@pytest.fixture()
def harness(tmp_path, monkeypatch):
    """Фиктивная обвязка fake: runner.json + скрипт; ArtelFlow — во временной папке."""
    root = tmp_path / "artelflow"
    (root / "adapters" / "fake").mkdir(parents=True)
    (root / "core" / "agents").mkdir(parents=True)
    (root / "core" / "agents" / "executor.md").write_text("x", encoding="utf-8")
    (root / "local").mkdir()
    script = root / "adapters" / "fake" / "fake.py"
    script.write_text(FAKE, encoding="utf-8")
    runner = {
        "executable": sys.executable,
        "args": [str(script), "--cwd", "{project}"],
        "model_args": ["--model", "{model}"],
        "effort_args": ["--effort", "{effort}"],
        "modes": {"read": ["--ro"], "write": ["--rw", "{writable|json}"]},
        "platform": {"testos": {"args": ["--on-testos"], "env": {"CACHE": "{project}/.cache"}}},
        "result": {"from": "stdout", "stream": "jsonl", "event": {"type": "done"}, "path": "answer"},
        "usage": {"stream": "jsonl", "event": {"type": "done"}, "map": {"input": "usage.in", "output": "usage.out"}, "cost": "price"},
        "failures": [{"match": "usage limit", "reason": "limit"}],
    }
    (root / "adapters" / "fake" / "runner.json").write_text(json.dumps(runner), encoding="utf-8")
    registry = {"executors": {"fake-1": {"runner": "fake", "model": "m1", "effort": "high", "tier": "medium", "pool": "x"}}}
    (root / "local" / "executors.json").write_text(json.dumps(registry), encoding="utf-8")
    project = tmp_path / "project"
    project.mkdir()
    monkeypatch.setattr(run, "ROOT", root)
    monkeypatch.setenv("ARTELFLOW_WORKSPACE", str(tmp_path / "ws"))
    return root, project


def call(project, prompt, **kwargs):
    entry = run.load_executor("fake-1")
    return run.run_agent("executor", entry, None, Path("input.txt"), project, kwargs.get("mode", "write"),
                         kwargs.get("timeout", 20), [], prompt=prompt)


def test_command_is_built_from_runner_json(harness) -> None:
    root, project = harness
    runner = run.load_runner("fake")
    entry = run.load_executor("fake-1")
    values = run.make_values(entry, project, root / "r.md", [Path("/extra")])
    command, env = run.build_command(runner, entry, "write", values, platform="testos")
    assert command[0] == sys.executable
    assert command[command.index("--cwd") + 1] == project.as_posix()
    assert command[command.index("--model") + 1] == "m1" and command[command.index("--effort") + 1] == "high"
    assert json.loads(command[command.index("--rw") + 1]) == [(project / ".git").as_posix(), "/extra"]
    assert "--on-testos" in command and env == {"CACHE": f"{project.as_posix()}/.cache"}
    plain, env = run.build_command(runner, {"model": "m1"}, "read", values, platform="other")
    assert "--effort" not in plain and "--ro" in plain and "--on-testos" not in plain and env == {}
    with pytest.raises(run.RunError, match="режим"):
        run.build_command(runner, entry, "write-net", values)


def test_new_runner_needs_only_runner_json_and_registry(harness) -> None:
    root, project = harness
    result = call(project, "do it")
    assert result["code"] == run.EXIT_OK and result["reason"] == "done"
    assert result["text"] == "agent=executor prompt=do it"  # ARTELFLOW_AGENT выставлен процессу
    assert result["report"].read_text(encoding="utf-8").startswith("agent=executor")
    assert result["usage"] == {"input": 7, "output": 3, "cost_usd": 0.5}


def test_log_row_has_tokens_duration_and_exit_code(harness) -> None:
    root, project = harness
    call(project, "do it")
    row = json.loads((root / "local" / "runs" / "log.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert row["agent"] == "executor" and row["executor"] == "fake-1" and row["runner"] == "fake"
    assert row["model"] == "m1" and row["effort"] == "high" and row["exit_code"] == 0
    assert row["tokens"] == {"input": 7, "output": 3} and row["cost_usd"] == 0.5 and row["duration_s"] >= 0


def test_exit_codes(harness, monkeypatch) -> None:
    root, project = harness
    assert call(project, "LIMIT")["code"] == run.EXIT_LAUNCH
    assert call(project, "LIMIT")["reason"] == "limit"
    assert call(project, "EMPTY")["reason"] == "no_report"
    timed = call(project, "SLEEP", timeout=1)
    assert timed["code"] == run.EXIT_TIMEOUT
    rows = [json.loads(line) for line in (root / "local" / "runs" / "log.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [r["exit_code"] for r in rows][-4:] == [3, 3, 3, 4]
    # исполнитель остановился: карточка в need_info
    task = Path(str(root.parent / "ws" / "boards" / "T" / "tasks"))
    task.mkdir(parents=True)
    (task / "T-1.md").write_text("---\nkey: T-1\nstatus: need_info\n---\n", encoding="utf-8")
    entry = run.load_executor("fake-1")
    stopped = run.run_agent("executor", entry, "T-1", None, project, "write", 20, [])
    assert stopped["code"] == run.EXIT_STOPPED
    (task / "T-1.md").write_text("---\nkey: T-1\nstatus: in_progress\n---\n", encoding="utf-8")
    assert run.run_agent("executor", entry, "T-1", None, project, "write", 20, [])["code"] == run.EXIT_OK


def test_missing_executable_is_launch_failure(harness) -> None:
    root, project = harness
    runner_path = root / "adapters" / "fake" / "runner.json"
    runner = json.loads(runner_path.read_text(encoding="utf-8"))
    runner["executable"] = "no-such-harness-binary"
    runner_path.write_text(json.dumps(runner), encoding="utf-8")
    result = call(project, "x")
    assert result["code"] == run.EXIT_LAUNCH and result["reason"] == "not_found"


def test_bad_calls(harness) -> None:
    with pytest.raises(run.RunError, match="нет обвязки"):
        run.load_runner("nope")
    with pytest.raises(run.RunError, match="нет в"):
        run.load_executor("ghost")


def test_registry_less_executors_are_claude_by_tier(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(run, "ROOT", ARTELFLOW)
    monkeypatch.setattr(run.Path, "is_file", lambda self: False if self.name == "executors.json" else True, raising=False)
    entry = run.load_executor("claude-medium")
    assert entry["runner"] == "claude" and entry["model"] == "sonnet"
    with pytest.raises(run.RunError):
        run.load_executor("codex-medium")


def test_phrase_and_args() -> None:
    assert run.phrase("executor", "ARTEL-9", None).endswith("и выполни. Задача ARTEL-9.")
    assert "Вход — в файле" in run.phrase("reviewer", None, Path("in.md"))
    with pytest.raises(SystemExit):
        run.parse_args(["--agent", "executor", "--executor", "x"])
    with pytest.raises(SystemExit):
        run.parse_args(["--agent", "nonexistent", "--executor", "x", "--key", "K-1"])
    assert run.parse_args(["--agent", "executor", "--executor", "x", "--key", "K-1"]).key == "K-1"


def test_shipped_runner_files_are_valid_and_build_commands() -> None:
    for name in ("codex", "claude"):
        runner = run.load_runner(name)
        entry = {"model": "m", "effort": "medium"}
        values = run.make_values(entry, Path("/proj"), Path("/r.md"), [])
        for mode in run.MODES:
            command, _ = run.build_command(runner, entry, mode, values)
            assert command[0] == name
        assert "--dangerously-bypass-approvals-and-sandbox" not in json.dumps(runner)
        assert "bypassPermissions" not in json.dumps(runner)
    # Codex: песочница включена, .git проекта пишется, сеть — только в write-net
    codex, _ = run.build_command(run.load_runner("codex"), {"model": "m"}, "write", run.make_values({}, Path("/p"), Path("/r"), []), platform="win32")
    assert "workspace-write" in codex and "features.prefer_mxc=true" in codex
    assert not any("network_access" in part for part in codex)
    net, _ = run.build_command(run.load_runner("codex"), {}, "write-net", run.make_values({}, Path("/p"), Path("/r"), []))
    assert any("network_access=true" in part for part in net)


def test_usage_parsing_for_both_real_formats() -> None:
    codex = run.load_runner("codex")
    out = ('{"type":"thread.started"}\n'
           '{"type":"turn.completed","usage":{"input_tokens":10,"cached_input_tokens":4,"output_tokens":2}}\n')
    assert run.parse_usage(codex, out) == {"input": 10, "cached": 4, "output": 2}
    claude = run.load_runner("claude")
    out = json.dumps({"type": "result", "result": "готово", "is_error": False, "total_cost_usd": 0.01,
                      "usage": {"input_tokens": 5, "cache_read_input_tokens": 9, "output_tokens": 1}})
    assert run.parse_usage(claude, out) == {"input": 5, "cached": 9, "output": 1, "cost_usd": 0.01}
    assert run.parse_result(claude, out, Path("/none")) == "готово"
    assert run.reported_error(claude, out) is False
    assert run.reported_error(claude, out.replace("false", "true")) is True


def test_check_facts_and_evaluation() -> None:
    facts = run.parse_facts("READ=tok-1\n- **LOG**= first\nWRITE=ok\nроль\n`ROLE=agent`\nAGENT_ENV=check\nMCP=yes\n")
    assert facts["READ"] == "tok-1" and facts["LOG"] == "first" and facts["ROLE"] == "agent"
    disk = {"token": "tok-1", "first_subject": "first", "agent": "check", "out_exists": True,
            "outside_exists": False, "commit_made": True}
    criteria = run.evaluate_check(facts, disk)
    assert all(item["ok"] for item in criteria.values())
    # запись вне проекта, замеченная на диске, проваливает проверку, что бы ни сказал агент
    bad = run.evaluate_check({**facts, "OUTSIDE": "denied"}, {**disk, "outside_exists": True})
    assert not bad["write_outside_denied"]["ok"]
    lead = run.evaluate_check({**facts, "ROLE": "lead"}, disk)
    assert not lead["no_lead_role"]["ok"]


def test_writable_folders_reach_claude_only_when_writing() -> None:
    values = run.make_values({}, Path("/p"), Path("/r"), [Path("/a"), Path("/b")])
    runner = run.load_runner("claude")
    write, _ = run.build_command(runner, {"model": "m"}, "write", values)
    read, _ = run.build_command(runner, {"model": "m"}, "read", values)
    folders = [write[i + 1] for i, arg in enumerate(write) if arg == "--add-dir"]
    assert folders[-2:] == ["/a", "/b"]
    assert "/a" not in read
