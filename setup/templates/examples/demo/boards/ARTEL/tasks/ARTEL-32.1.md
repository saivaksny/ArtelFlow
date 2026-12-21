---
key: ARTEL-32.1
board: ARTEL
title: Реестр исполнителей и выбор кандидатов в context.build
status: open
priority: high
sprint: null
assignee: andrey
role: backend-разработчик
observers: []
components:
  - MCP
  - Адаптеры
tags: []
created_at: '2026-12-21'
updated_at: '2026-12-21'
resolution: null
---

## Связи

- [[ARTEL-32]] relates — шаг родителя (read: required)

## Описание

Код по контракту родителя ARTEL-32: загрузка needs из core/catalogs/models.json, реестра машины <ArtelFlow>/local/executors.json и executor_pools из domains/project/values.yaml; функция выбора кандидатов; context.build возвращает executors; хук SessionStart Claude показывает таблицу исполнителей.

## Контекст

Образец загрузки и ошибок — mcp/git-context/src/git_context_mcp/models.py (load_models, resolve_model_tier, ConfigurationError с путём). Уровень задачи в context.build — git_tasks/assembly.py (model_tier). Модели уровней платформы Claude — core/catalogs/platform-models.json, его кладёт adapters/claude/build.py из manifest.json models. Строка моделей в хуке — adapters/claude/hooks/session_start.py, models_line. Папка ArtelFlow — artelflow_home в checks/risk.py. Образец локальной папки вне git — errors/.

## Ожидаемый результат

context.build возвращает executors — упорядоченный список {id, runner, model, profile, tier, pool} для агента executor; хук печатает таблицу исполнителей реестра; ключ needs в core/catalogs/models.json; пример реестра в setup/templates; local/ в .gitignore; плагин пересобран.

## Критерии приёмки

- context.build возвращает executors по правилу выбора родителя; без реестра — кандидаты из моделей уровней платформы, как в контракте.
- Тесты: порядок по уровню, затем prefer, затем id; фильтр can ⊇ needs; фильтр executor_pools; реестра нет; битый реестр — ConfigurationError с путём файла.
- Хук SessionStart с реестром показывает таблицу исполнителей (id, runner, модель, уровень, pool, умения), без реестра — прежнюю строку «Модели уровней».
- uv run pytest в mcp/git-context и pytest adapters/tests setup/tests проходят; adapters/claude/build.py пересобрал плагин без расхождений.

## Вне scope

- Тексты hand-off, планировщика и ревьюера — ARTEL-32.2.
- Запуск через Codex и проверка доступности исполнителя — ARTEL-31.
- Агент-исследователь — ARTEL-25.

## Ограничения

- Контракт родителя не меняется; расхождение — need_info, а не своя версия.
- Формат карточки не меняется; существующие ключи models.json и поле model_tier context.build сохраняются.
- Ключи API и секреты реестр не читает и не печатает.

## Итог

## Комментарии
