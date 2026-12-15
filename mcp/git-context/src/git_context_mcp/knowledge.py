from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .errors import ConfigurationError
from .paths import workspace_path


_TASK_ID_RE = re.compile(r"^[A-Za-zА-Яа-яЁё0-9_-]+-[0-9]+$")


def _inside_git_repo(path: Path) -> bool:
    """Workspace — корень git-репозитория или папка внутри него, как демо-доска ArtelFlow."""
    return any((folder / ".git").exists() for folder in (path, *path.parents))


@dataclass(frozen=True)
class KnowledgeRepo:
    repo_name: str
    repo_path: Path

    def __post_init__(self) -> None:
        object.__setattr__(self, "repo_path", self.repo_path.resolve())

    @classmethod
    def from_default_layout(cls, project_root: Path, repo_name: str = "workspace") -> "KnowledgeRepo":
        repo_path = workspace_path(project_root, repo_name)
        if not repo_path.exists():
            raise ConfigurationError(f"Knowledge repo not found: {repo_path}")
        if not _inside_git_repo(repo_path):
            raise ConfigurationError(f"Knowledge repo is not inside a Git repository: {repo_path}")

        return cls(repo_name=repo_name, repo_path=repo_path)

    def write_task_context(
        self,
        task_id: str,
        markdown: str,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        safe_task_id = _normalize_task_id(task_id)
        if not isinstance(markdown, str) or not markdown.strip():
            raise ConfigurationError("Task context markdown must be a non-empty string.")

        context_dir = self._task_context_dir()
        target = (context_dir / f"{safe_task_id}.md").resolve()
        if target.parent != context_dir:
            raise ConfigurationError(f"Unsafe task context path: {target}")

        relative_path = target.relative_to(self.repo_path).as_posix()
        warnings: list[str] = []

        if target.exists() and not overwrite:
            warnings.append("Context file already exists. Pass overwrite=true to replace it.")
            return {
                "status": "exists",
                "repo": self.repo_name,
                "path": relative_path,
                "absolute_path": str(target),
                "bytes": target.stat().st_size,
                "warnings": warnings,
            }

        context_dir.mkdir(parents=True, exist_ok=True)
        target.write_text(markdown, encoding="utf-8", newline="\n")

        return {
            "status": "updated" if overwrite else "created",
            "repo": self.repo_name,
            "path": relative_path,
            "absolute_path": str(target),
            "bytes": len(markdown.encode("utf-8")),
            "warnings": warnings,
        }

    def _task_context_dir(self) -> Path:
        context_dir = (self.repo_path / "contexts" / "tracker").resolve()
        try:
            context_dir.relative_to(self.repo_path)
        except ValueError as exc:
            raise ConfigurationError(f"Unsafe task context directory: {context_dir}") from exc

        return context_dir


def _normalize_task_id(task_id: str) -> str:
    if not isinstance(task_id, str):
        raise ConfigurationError("Task ID must be a string.")

    normalized = task_id.strip()
    if not _TASK_ID_RE.fullmatch(normalized):
        raise ConfigurationError(
            "Unsafe task ID. Expected Tracker key format like MAIN-21."
        )

    return normalized
