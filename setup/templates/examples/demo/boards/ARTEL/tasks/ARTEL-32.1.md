---
key: ARTEL-32.1
board: ARTEL
title: Реестр исполнителей и выбор кандидатов в context.build
status: closed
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
resolution: done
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

Сделано: mcp/git-context/src/git_context_mcp/executors.py (загрузка и проверка реестра <ArtelFlow>/local/executors.json, executor_pools из values.yaml, select_executors, build_executors); context.build возвращает executors; ключ needs в core/catalogs/models.json; хук SessionStart печатает таблицу исполнителей реестра, без реестра — строку «Модели уровней»; пример setup/templates/executors.example.json; /local/ в .gitignore; плагин пересобран.

Проверки: uv run pytest в mcp/git-context — 109 passed; adapters/tests и setup/tests — 27 passed; build.py отработал.

Выборы роли: порядок кандидатов — уровень задачи, затем по возрастанию силы; внутри — индекс pool в prefer (нет в prefer — после всех), затем id. Уровень задачи session или неизвестный — executors пуст. Без реестра id кандидатов claude-<уровень>, модель из platform-models.json, нет файла — имя уровня. Битый реестр в context.build — ConfigurationError с путём; в хуке — строка с путём вместо таблицы.

Приёмка ведущего 2026-12-21: критерии выполнены. Тесты: mcp/git-context — 109 passed, adapters/tests и setup/tests — 27 passed. Выбор сверен на примере реестра: medium → codex-medium, claude-medium, claude-strong; executor_pools [claude-sub] → без Codex; без реестра → claude-medium (sonnet), claude-strong (opus); уровень session → пусто. Замечания вне критериев: модель Codex в setup/templates/executors.example.json устарела — правит ARTEL-31; без platform-models.json (запуск MCP из исходников) модель в кандидатах без реестра — имя уровня. Ревью — оператор при закрытии ARTEL-32.

## Комментарии
