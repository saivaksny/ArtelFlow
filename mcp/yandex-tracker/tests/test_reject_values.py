import pytest

from git_context_mcp.errors import ConfigurationError
from yandex_tracker_mcp import server


def test_reject_unknown_task_values_passes_known() -> None:
    allowed = {"components": ["Agent/MCP"], "tags": ["MVP"]}
    # Should not raise.
    server._reject_unknown_task_values(
        {"components": ["Agent/MCP"], "tags": ["MVP"]}, allowed
    )


def test_reject_unknown_task_values_rejects_unknown_tag() -> None:
    allowed = {"components": ["Agent/MCP"], "tags": ["MVP"]}
    with pytest.raises(ConfigurationError):
        server._reject_unknown_task_values({"tags": ["vin"]}, allowed)


def test_reject_unknown_task_values_rejects_unknown_component() -> None:
    allowed = {"components": ["Agent/MCP"], "tags": ["MVP"]}
    with pytest.raises(ConfigurationError):
        server._reject_unknown_task_values({"components": ["Nope"]}, allowed)
