"""Карта исполнителей: кому отдать задачу по уровню, умениям и источнику оплаты.

Требования агента — `needs` в `core/catalogs/models.json`; реестр машины —
`<ArtelFlow>/local/executors.json` (вне git); разрешённые источники оплаты проекта —
`executor_pools` в `domains/project/values.yaml` workspace. Реестра нет — кандидаты
строятся из моделей уровней Claude: `core/catalogs/platform-models.json` в сборке
или `adapters/claude/manifest.json` в исходниках.
Ключи API реестр не хранит и здесь не читаются.

Обвязка записи — её `runner`: имя папки `adapters/<runner>/` с `runner.json`, запускает её
`adapters/run.py`. Исполнитель, не прошедший `run.py --check` (`local/runs/check-<id>.json`
с `passed: false`), кандидатом не становится; не проверенный — остаётся.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .errors import ConfigurationError
from .paths import artelflow_root, core_path, workspace_path
from .yaml_support import load_yaml

REGISTRY_RELATIVE_PATH = "local/executors.json"
PLATFORM_MODELS_RELATIVE_PATH = "catalogs/platform-models.json"
CLAUDE_MANIFEST_RELATIVE_PATH = "adapters/claude/manifest.json"
VALUES_RELATIVE_PATH = "domains/project/values.yaml"
RUNNER_FILE = "adapters/{runner}/runner.json"
CHECK_RELATIVE_PATH = "local/runs/check-{id}.json"
FALLBACK_RUNNER = "claude"
FALLBACK_POOL = "claude-sub"
FALLBACK_CAN = ["code", "web"]
FIELDS = ("id", "runner", "model", "profile", "effort", "tier", "pool")


def available_runners(project_root: Path) -> set[str]:
    """Обвязки ArtelFlow: папки adapters/<имя> с runner.json."""
    return {path.parent.name for path in (artelflow_root(project_root) / "adapters").glob("*/runner.json")}


def load_checks(project_root: Path, ids) -> dict[str, bool]:
    """Результат допуска по id: True — прошёл, False — не прошёл; не проверенных в словаре нет."""
    result = {}
    for name in ids:
        path = artelflow_root(project_root) / CHECK_RELATIVE_PATH.format(id=name)
        if path.is_file():
            try:
                result[name] = bool(json.loads(path.read_text(encoding="utf-8")).get("passed"))
            except ValueError:
                result[name] = False
    return result


def registry_path(project_root: Path) -> Path:
    return artelflow_root(project_root) / REGISTRY_RELATIVE_PATH


def load_registry(path: Path, runners: set[str] | None = None) -> dict[str, Any] | None:
    """Реестр исполнителей или None, если файла нет. Битый — ConfigurationError с путём.
    runners — имена существующих обвязок; не задан — имя runner не проверяется."""
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise ConfigurationError(f"{path}: не JSON ({error})") from error
    if not isinstance(data, dict):
        raise ConfigurationError(f"{path}: нужен объект с ключом executors")
    executors = data.get("executors")
    if not isinstance(executors, dict):
        raise ConfigurationError(f"{path}: executors должен быть объектом")
    prefer = data.get("prefer", [])
    if not isinstance(prefer, list) or not all(isinstance(p, str) for p in prefer):
        raise ConfigurationError(f"{path}: prefer должен быть списком строк")
    for name, item in executors.items():
        if not isinstance(item, dict):
            raise ConfigurationError(f"{path}: executors.{name} должен быть объектом")
        for field in ("runner", "model", "tier", "pool"):
            if not isinstance(item.get(field), str) or not item[field]:
                raise ConfigurationError(f"{path}: executors.{name}.{field} — нужна непустая строка")
        if runners is not None and item["runner"] not in runners:
            raise ConfigurationError(f"{path}: executors.{name}.runner — {item['runner']!r}, нет adapters/{item['runner']}/runner.json; есть: {', '.join(sorted(runners)) or 'ни одной'}")
        effort = item.get("effort")
        if effort is not None and not isinstance(effort, str):
            raise ConfigurationError(f"{path}: executors.{name}.effort должен быть строкой")
        profile = item.get("profile")
        if profile is not None and not isinstance(profile, str):
            raise ConfigurationError(f"{path}: executors.{name}.profile должен быть строкой")
        can = item.get("can", [])
        if not isinstance(can, list) or not all(isinstance(c, str) for c in can):
            raise ConfigurationError(f"{path}: executors.{name}.can должен быть списком строк")
    return {"prefer": prefer, "executors": executors}


def load_executor_pools(project_root: Path) -> list[str] | None:
    """executor_pools проекта; None — ключа или файла нет, разрешены все."""
    path = (workspace_path(project_root) / VALUES_RELATIVE_PATH).resolve()
    if not path.is_file():
        return None
    data = load_yaml(path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise ConfigurationError(f"{path}: нужен объект")
    pools = data.get("executor_pools")
    if pools is None:
        return None
    if not isinstance(pools, list) or not all(isinstance(p, str) for p in pools):
        raise ConfigurationError(f"{path}: executor_pools должен быть списком строк")
    return pools


def load_platform_models(project_root: Path) -> tuple[dict[str, str], str | None]:
    platform_path = core_path(project_root) / PLATFORM_MODELS_RELATIVE_PATH
    manifest_path = artelflow_root(project_root) / CLAUDE_MANIFEST_RELATIVE_PATH
    path = platform_path if platform_path.is_file() else manifest_path
    if not path.is_file():
        return {}, (
            f"Модели Claude не найдены: отсутствуют {platform_path} и {manifest_path}. "
            "Кандидаты без реестра машины недоступны."
        )
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise ConfigurationError(f"{path}: не JSON ({error})") from error
    if path == manifest_path:
        data = data.get("models") if isinstance(data, dict) else None
        if not isinstance(data, dict):
            raise ConfigurationError(f"{path}: models должен быть объектом уровень → модель")
    elif not isinstance(data, dict):
        raise ConfigurationError(f"{path}: нужен объект уровень → модель")
    return data, None


def select_executors(
    agent: str,
    task_tier: str | None,
    models: dict[str, Any],
    registry: dict[str, Any] | None,
    platform_models: dict[str, str],
    pools: list[str] | None,
    checks: dict[str, bool] | None = None,
) -> list[dict[str, Any]]:
    """Упорядоченные кандидаты для агента: сначала уровня задачи, затем сильнее;
    внутри уровня — по порядку prefer, затем по id."""
    tiers = list(models["tiers"])  # от сильного к слабому
    if task_tier not in tiers:
        return []
    needs = set((models.get("needs") or {}).get(agent, []))
    if registry is None:
        pool = FALLBACK_POOL
        entries = {
            f"claude-{tier}": {"runner": FALLBACK_RUNNER, "model": model,
                               "tier": tier, "pool": pool, "can": FALLBACK_CAN}
            for tier, model in platform_models.items()
            if isinstance(model, str) and model.strip()
        }
        prefer: list[str] = []
    else:
        entries, prefer = registry["executors"], registry["prefer"]
    # допустимые уровни: уровень задачи и сильнее, в порядке «ближе к уровню задачи»
    allowed = tiers[: tiers.index(task_tier) + 1][::-1]

    def rank(pool: str) -> int:
        return prefer.index(pool) if pool in prefer else len(prefer)

    chosen = []
    for name, item in entries.items():
        if item["tier"] not in allowed or not needs <= set(item.get("can", [])):
            continue
        if pools is not None and item["pool"] not in pools:
            continue
        if (checks or {}).get(name) is False:
            continue
        chosen.append((allowed.index(item["tier"]), rank(item["pool"]), name, item))
    chosen.sort(key=lambda row: row[:3])
    return [
        {"id": name, "runner": item["runner"], "model": item["model"], "profile": item.get("profile"),
         "effort": item.get("effort"), "check": "passed" if (checks or {}).get(name) else "unchecked",
         "tier": item["tier"], "pool": item["pool"]}
        for _, _, name, item in chosen
    ]


def build_executors(
    project_root: Path, task_tier: str | None, models: dict[str, Any]
) -> tuple[list[dict[str, Any]], str | None]:
    """Кандидаты для executor и предупреждение об отсутствии моделей для запуска без реестра."""
    registry = load_registry(registry_path(project_root), available_runners(project_root))
    platform_models, warning = load_platform_models(project_root) if registry is None else ({}, None)
    ids = registry["executors"] if registry is not None else [f"claude-{tier}" for tier in platform_models]
    executors = select_executors(
        "executor",
        task_tier,
        models,
        registry,
        platform_models,
        load_executor_pools(project_root),
        load_checks(project_root, ids),
    )
    return executors, warning
