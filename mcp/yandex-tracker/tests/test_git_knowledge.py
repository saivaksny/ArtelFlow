from pathlib import Path
import subprocess

from yandex_tracker_mcp.git_knowledge import GitKnowledgeRepo


def test_git_commands_do_not_inherit_stdio_stdin(monkeypatch) -> None:
    calls = []

    def fake_run(*args, **kwargs):
        calls.append((args, kwargs))
        return subprocess.CompletedProcess(args=args[0], returncode=0, stdout="abc123\n", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)

    repo = GitKnowledgeRepo(repo_name="agent-knowledge", repo_path=Path("agent-knowledge"))

    assert repo.resolve_ref("agent-knowledge", "master") == "abc123"
    assert calls
    assert calls[0][1]["stdin"] is subprocess.DEVNULL
