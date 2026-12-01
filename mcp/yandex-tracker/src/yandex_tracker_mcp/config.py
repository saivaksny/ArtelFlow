from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from git_context_mcp.errors import ConfigurationError


@dataclass(frozen=True)
class TrackerConfig:
    token: str
    cloud_org_id: str
    base_url: str


def tracker_config_from_env(project_root: Path | None = None) -> TrackerConfig:
    if project_root is not None:
        load_dotenv(project_root / ".env")

    token = _empty_to_none(os.environ.get("YANDEX_TRACKER_TOKEN"))
    cloud_org_id = _empty_to_none(os.environ.get("YANDEX_TRACKER_CLOUD_ORG_ID"))
    base_url = os.environ.get("YANDEX_TRACKER_BASE_URL", "https://api.tracker.yandex.net/v3").rstrip("/")

    missing = []
    if token is None:
        missing.append("YANDEX_TRACKER_TOKEN")
    if cloud_org_id is None:
        missing.append("YANDEX_TRACKER_CLOUD_ORG_ID")
    if missing:
        raise ConfigurationError(
            "Missing required environment variables for Yandex Tracker API: "
            + ", ".join(missing)
        )

    return TrackerConfig(
        token=token,
        cloud_org_id=cloud_org_id,
        base_url=base_url,
    )


def _empty_to_none(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def load_dotenv(path: Path) -> None:
    if not path.exists():
        return

    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue

        key, value = stripped.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value
