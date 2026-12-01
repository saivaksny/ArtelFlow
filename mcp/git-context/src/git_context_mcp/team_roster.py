from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .errors import ConfigurationError
from .paths import workspace_path
from .yaml_support import load_yaml


# Команда — данные проекта, лежит в workspace.
TEAM_RELATIVE_PATH = "domains/project/team.md"
_YAML_BLOCK_RE = re.compile(r"```yaml\s*\n(.*?)\n```", re.DOTALL)


def load_team_roster(roster_path: Path) -> list[dict[str, Any]]:
    """Read team members from team.md YAML snippets."""
    if not roster_path.exists():
        raise ConfigurationError(f"team.md not found: {roster_path}")

    members: list[dict[str, Any]] = []
    for match in _YAML_BLOCK_RE.finditer(roster_path.read_text(encoding="utf-8")):
        data = load_yaml(match.group(1)) or {}
        if not isinstance(data, dict):
            continue
        member_id = _optional_str(data.get("id"))
        display_name = _optional_str(data.get("display_name"))
        if member_id is None or display_name is None:
            continue
        members.append(
            {
                "id": member_id,
                "display_name": display_name,
                "tracker_login": _optional_str(data.get("tracker_login")),
                "roles": _str_list(data.get("roles")),
                "type": _optional_str(data.get("type")),
            }
        )
    return members


def load_team_roster_from_layout(project_root: Path) -> list[dict[str, Any]]:
    """Команда проекта: workspace/domains/project/team.md. Файла нет — команды нет."""
    roster_path = (workspace_path(project_root) / TEAM_RELATIVE_PATH).resolve()
    if not roster_path.exists():
        return []
    return load_team_roster(roster_path)


def assignable_ids(team_roster: list[dict[str, Any]]) -> list[str]:
    """Ids allowed in assignee/observers: team members without technical users."""
    return [member["id"] for member in team_roster if member.get("type") != "technical_user"]


def _optional_str(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    return str(value)


def _str_list(raw: Any) -> list[str]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        return []
    return [item.strip() for item in raw if isinstance(item, str) and item.strip()]
