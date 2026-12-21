---
key: ARTEL-32.4
board: ARTEL
title: 'Кандидаты без реестра из исходников: модель из manifest.json, а не имя уровня'
status: open
priority: normal
sprint: null
assignee: andrey
role: backend-разработчик
observers: []
components:
  - MCP
tags: []
created_at: '2026-12-21'
updated_at: '2026-12-21'
resolution: null
---

## Связи

- [[ARTEL-32]] relates — шаг родителя (read: required)

## Описание

Без реестра машины executors.py строит кандидатов claude-<уровень> с моделью из <core>/catalogs/platform-models.json. Этот файл кладёт только сборка плагина; при запуске MCP из исходников его нет, и модель становится именем уровня (medium). С единым запуском это сбой: claude --model medium не стартует.

## Контекст

mcp/git-context/src/git_context_mcp/executors.py: load_platform_models (стр. ~109), select_executors (стр. ~140, platform_models.get(tier, tier)). Источник моделей уровней Claude — ключ models в adapters/claude/manifest.json; adapters/claude/build.py (стр. ~123) кладёт его в плагин как core/catalogs/platform-models.json. Папка ArtelFlow — artelflow_root в mcp/git-context/src/git_context_mcp/paths.py. Тесты — mcp/git-context/tests/test_executors.py.

## Ожидаемый результат

Без platform-models.json модели уровней берутся из models в <ArtelFlow>/adapters/claude/manifest.json; нет и его — кандидат без модели в executors не попадает, в warnings context.build — предупреждение.

## Критерии приёмки

- Тест: нет platform-models.json, есть manifest.json — модели из manifest (sonnet для medium).
- Тест: нет ни того, ни другого — имя уровня не подставляется моделью.
- Есть platform-models.json — поведение прежнее.
- uv run pytest в mcp/git-context проходит.

## Вне scope

- Реестр машины и run.py не меняются.

## Ограничения

- Контракт выбора ARTEL-32 не меняется.
- Коммит прямо в main с ключом задачи; push из песочницы недоступен — не пытайся, его сделает ведущий.

## Итог

## Комментарии
