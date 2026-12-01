from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

from git_context_mcp.errors import ConfigurationError
from git_context_mcp.paths import workspace_path


@dataclass(frozen=True)
class LoadedKnowledgeFile:
    path: str
    text: str


@dataclass(frozen=True)
class MissingKnowledgeFile:
    path: str
    reason: str


class GitKnowledgeRepo:
    def __init__(self, repo_name: str, repo_path: Path) -> None:
        self.repo_name = repo_name
        self.repo_path = repo_path.resolve()

    @classmethod
    def from_default_layout(cls, project_root: Path, repo_name: str = "agent-knowledge") -> "GitKnowledgeRepo":
        repo_path = workspace_path(project_root, repo_name)
        if not repo_path.exists():
            raise ConfigurationError(f"Knowledge repo not found: {repo_path}")
        if not (repo_path / ".git").exists():
            raise ConfigurationError(f"Knowledge repo is not a Git repository: {repo_path}")

        return cls(repo_name=repo_name, repo_path=repo_path)

    def resolve_ref(self, repo: str, ref: str) -> str:
        if repo != self.repo_name:
            raise ConfigurationError(f"Unknown repo: {repo}")
        if _is_unsafe_ref(ref):
            raise ConfigurationError(f"Unsafe Git ref: {ref}")

        result = self._git("rev-parse", "--verify", f"{ref}^{{commit}}")
        if result.returncode != 0:
            detail = _format_git_error(result.stderr)
            raise ConfigurationError(f"Cannot resolve Git ref {ref}: {detail}")

        return result.stdout.strip()

    def get_file(self, repo: str, ref: str, path: str) -> LoadedKnowledgeFile | MissingKnowledgeFile:
        if repo != self.repo_name:
            return MissingKnowledgeFile(path=path, reason=f"Unknown repo: {repo}")

        normalized_path = _normalize_repo_path(path)
        if normalized_path is None:
            return MissingKnowledgeFile(path=path, reason="Unsafe path")

        if _is_unsafe_ref(ref):
            return MissingKnowledgeFile(path=path, reason="Unsafe Git ref")

        result = self._git("show", f"{ref}:{normalized_path}")
        if result.returncode != 0:
            return MissingKnowledgeFile(path=path, reason=_format_git_error(result.stderr))

        return LoadedKnowledgeFile(path=path, text=result.stdout)

    def _git(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", "-C", str(self.repo_path), *args],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            text=True,
            check=False,
        )


def _normalize_repo_path(path: str) -> str | None:
    normalized = path.replace("\\", "/")
    if (
        not normalized
        or ":" in normalized
        or normalized.startswith("/")
        or normalized.startswith("//")
        or normalized.startswith("../")
        or "/../" in normalized
        or normalized == ".."
    ):
        return None

    return normalized


def _is_unsafe_ref(ref: str) -> bool:
    return (
        not ref
        or ref.startswith("-")
        or any(char.isspace() for char in ref)
        or ".." in ref
        or ref.endswith(".lock")
        or "@{" in ref
        or "\\" in ref
        or ref.startswith("/")
    )


def _format_git_error(stderr: str) -> str:
    detail = stderr.strip().splitlines()
    if not detail:
        return "Git command failed"

    return detail[-1]
