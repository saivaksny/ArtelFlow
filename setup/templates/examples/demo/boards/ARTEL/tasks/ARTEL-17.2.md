---
key: ARTEL-17.2
board: ARTEL
title: Поле model в карточке и уровень задачи в context.build
status: open
priority: normal
sprint: null
assignee: andrey
role: backend-разработчик
observers: []
components:
  - MCP
tags: []
created_at: '2026-12-16'
updated_at: '2026-12-16'
resolution: null
---

## Связи

- [[ARTEL-17]] relates — шаг родителя (read: required)
- [[ARTEL-17.1]] depends on — уровни ролей читаются из models.json

## Описание

Карточка получает необязательное поле `model` с уровнем, а `context.build` возвращает уровень задачи — одна функция для ведущего сейчас и графа потом.

## Контекст

Шаг 2 ARTEL-17; решения — `Итог` ARTEL-17, данные уровней — `core/catalogs/models.json` из ARTEL-17.1. Решения строк `resources` (allow/ask/deny) MCP уже считает для `task_resources` в `context.build`.

## Ожидаемый результат

Новая версия `mcp/git-context`: поле `model` в схеме и проверках, уровень задачи в `context.build`, тесты; строка поля в `task-fields.md`.

## Критерии приёмки

- `task.create`, `task.update` и `check-cards` принимают `model` только из уровней `models.json` или без поля.
- `context.build` возвращает уровень задачи и откуда он: поле `model`; иначе базовый уровень роли, поднятый на один при строке `resources` с `ask` или `deny`, не выше `strong`; у роли `session` — `session`.
- Одинаковая карточка даёт одинаковый уровень; каждая ветка выбора покрыта тестом.
- Старые карточки без поля проходят проверку; тесты MCP проходят.

## Вне scope

- Как запускать исполнителя — ARTEL-20.
- Конкретная модель платформы: MCP отдаёт уровень, модель называет адаптер.

## Ограничения

- Признак «изменение из «Когда применяется» `lineage`» программа не распознаёт: его ведущий оформляет полем `model`; функция считает только поле `model` и решения `resources`.
- Уровни и базовые уровни ролей — только из `models.json`, в коде их нет.

## Итог

## Комментарии
