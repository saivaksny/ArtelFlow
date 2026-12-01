from __future__ import annotations

from typing import Any

from .errors import ConfigurationError


def _yaml_module() -> Any:
    try:
        import yaml
    except ModuleNotFoundError as exc:  # pragma: no cover - depends on local env
        raise ConfigurationError(
            "PyYAML is required. Install project dependencies, for example: "
            "python -m pip install -e ."
        ) from exc

    return yaml


def load_yaml(text: str) -> Any:
    yaml = _yaml_module()
    return yaml.safe_load(text)


def dump_yaml(data: Any) -> str:
    yaml = _yaml_module()

    class IndentedSafeDumper(yaml.SafeDumper):
        def increase_indent(self, flow: bool = False, indentless: bool = False) -> Any:
            return super().increase_indent(flow=flow, indentless=False)

    return yaml.dump(data, Dumper=IndentedSafeDumper, allow_unicode=True, sort_keys=False)
