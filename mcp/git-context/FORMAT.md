# Формат доски и карточки

Как git-context хранит задачи в workspace. Карточки пишет и читает MCP; руками файл правят только при восстановлении — например, по рецепту конфликта в `core/workflows/sync-workspace.md` — и проверяют `git-context check-cards`.

- Зависит от: `core/catalogs/task-catalog.yaml` — поля, значения, статусы и переходы, типы связей.
- Используется в: `src/git_context_mcp/git_tasks/` (`format.py` — разбор и запись, `check.py` — проверка).

## Доска

```text
boards/<BOARD>/
  _meta.yaml      ключ доски, спринты, счётчик номеров
  dashboard.md    доска в Obsidian (Dataview)
  tasks/<BOARD>-<N>.md
```

```yaml
board: MAIN
current_sprint: null        # имя из sprints или null — бэклог
next_task_number: 1         # подсказка; номер новой задачи не ниже наибольшего на доске + 1
sprints:
  - name: Спринт 1
    status: active
statuses: [open, in_progress, need_info, closed]
```

Ключ задачи — `<BOARD>-<N>`, файл — `tasks/<BOARD>-<N>.md`. Номер не переиспользуется. Шаг родительской задачи — `<BOARD>-<N>.<M>`: `task.create` с `parent` в черновике берёт следующий свободный `M` и добавляет связь `relates` с причиной «шаг родителя» и `(read: required)`; счётчик доски шаги не двигают. Уровней два: родитель шага не может быть шагом.

## Карточка

Frontmatter — поля, тело — секции `##` в фиксированном порядке. Пустая секция остаётся заголовком.

```markdown
---
key: MAIN-2
board: MAIN
title: Сверстать список заказов
status: open
priority: normal
sprint: null
assignee: null              # id из domains/project/team.md workspace
role: frontend-разработчик
model: strong               # необязательно: уровень из tiers core/catalogs/models.json; пустое поле не пишется
observers: []
components: []
tags: []
resources:                  # что задача меняет: <ресурс>: <действие> из domains/project/resources; пустое поле не пишется
  - 'public-api: совместимое изменение'
created_at: '2026-11-28'
updated_at: '2026-11-28'
resolution: null
---

## Связи

- [[MAIN-1]] depends on — нужен контракт (read: required)

## Контекстные файлы

- [[domains/backend/INDEX.md]] — текущий API

## Описание

## Контекст

## Ожидаемый результат

## Критерии приёмки

## Вне scope

## Ограничения

## Итог

## Комментарии

- 2026-11-28: Начал с полей заказа.
```

## Связи

Строка `- [[<KEY>]] <тип> — <причина> (read: <policy>)`. Типы — `links` в `task-catalog.yaml` (`depends on`, `is dependent by`, `relates`, `duplicates`, `revises`, `continues`); `read` — `required`, `optional`, `not_needed`. Связь пишется в одной карточке; обратную сторону `context.build` вычисляет сам (`incoming_links`).

## Риски путаницы

- `## Контекстные файлы` — пути в workspace, а не ключи задач; файлы `core/` туда не входят.
- `next_task_number` — не источник номера: после merge он может отстать, MCP берёт наибольший номер на доске.
- `resolution` ставит MCP: при закрытии `done` или `declined` (обоснованный отказ), при переоткрытии `null`. `fixed` в старых карточках значит `done`.
- `model` — ключ из `tiers` `core/catalogs/models.json`; MCP отклоняет другие значения. `context.build` возвращает `model_tier: {tier, source}`: `card` — поле `model`; `role` — базовый уровень роли из `models.json`; `raised` — он же, поднятый на один при строке `resources` с `ask`/`deny` (потолок — сильнейший уровень, тогда `role`). У роли `session` уровень `session`. Признак «Когда применяется» `lineage` программа не видит — его ставит ведущий полем `model`.
- `resources` — строки «ресурс: действие». Без кавычек YAML читает строку как пару «ключ: значение»; MCP принимает обе записи и пишет строкой в кавычках.
