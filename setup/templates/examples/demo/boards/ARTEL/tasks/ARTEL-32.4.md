---
key: ARTEL-32.4
board: ARTEL
title: 'Кандидаты без реестра из исходников: модель из manifest.json, а не имя уровня'
status: closed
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
resolution: done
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

- Коммит `3c56401` в `main`. Без реестра `context.build` берёт модели Claude из `core/catalogs/platform-models.json`, а при его отсутствии — из поля `models` в `adapters/claude/manifest.json`. Тесты подтверждают приоритет файла сборки и выбор `sonnet` для `medium` из манифеста.
- Если оба файла отсутствуют, `executors` пуст и `warnings` содержит сообщение с путями к обоим файлам. При неполной карте пропускаются уровни без модели. При наличии реестра `context.build` использует его записи.
- `uv run pytest` в `mcp/git-context`: 112 тестов прошли.

Приёмка ведущего 2026-12-21: критерии выполнены, uv run pytest в mcp/git-context — 112 passed, diff в границах карточки. Первая карточка, выполненная через run.py: исполнитель codex-medium (gpt-6.2-sol, effort medium), режим write-net, 138 с, ~741 тыс. входных токенов (из них ~691 тыс. из кеша), 4,8 тыс. выходных, код 0. Push сделал ведущий: из песочницы он закрыт.

## Комментарии
