---
key: ARTEL-17.2
board: ARTEL
title: Поле model в карточке и уровень задачи в context.build
status: in_progress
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
- [[ARTEL-15]] revises — порог по файлам снят, стоп только по 600 строкам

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

- Поле карточки — `model` во frontmatter, значение — ключ из `tiers` `core/catalogs/models.json`; список допустимых значений в коде и в `task-catalog.yaml` не дублируется.
- `context.build` возвращает поле `model_tier`: `{"tier": <уровень или session>, "source": "card" | "role" | "raised"}`; `raised` — базовый уровень роли, поднятый по ресурсу с `ask`/`deny`. Порядок уровней для повышения: `cheap` < `medium` < `strong`.
- Признак «изменение из «Когда применяется» `lineage`» программа не распознаёт: его ведущий оформляет полем `model`; функция считает только поле `model` и решения `resources`.
- Уровни и базовые уровни ролей — только из `models.json`, в коде их нет.
- Строка поля `model` в `core/catalogs/task-fields.md` — часть этой задачи: без неё ведущий не узнает о поле.

## Итог

Сделано: `mcp/git-context` — новый `models.py` (чтение `core/catalogs/models.json`, выбор уровня), поле `model` в `task.create`, `task.update`, `task.prepare` и `check-cards` только из `tiers`; `context.build` возвращает `model_tier` `{tier, source}`. Поле описано в `task-fields.md`, `FORMAT.md`, `README.md`.

Проверки: тесты MCP 101 (новый `test_models.py` — каждая ветка выбора), адаптеров и установки 27, сборка плагина, `check-cards` демо-доски — 0 ошибок.

Решения исполнителя в роли: у роли уже `strong` повышать некуда — `source: role`; порядок уровней — порядок ключей `tiers` в `models.json` от сильного к слабому (записано в его `purpose`); нет `models.json` или роли в нём — `model_tier: null` и предупреждение.

Приёмка (ведущий): критерии выполнены. Исполнитель (Sonnet, уровень `medium`) остановился по порогу 10 файлов: 15 файлов при ~300 строках, почти половина — тесты, документация и карточка. По этому случаю оператор снял порог по файлам, остался 600 строк (`change-and-check`, «Маршрут») — пересмотр тезиса ARTEL-15. Влито прямо в `main` без PR и ревьюера: до публикации ArtelFlow так, решение оператора.

## Комментарии

- 2026-12-16: Проверка готовности перед передачей: дописан контракт — место и значения поля `model`, имя и форма ответа `context.build` (`model_tier`), порядок уровней. Задача передаётся исполнителю-субагенту, роль backend, уровень `medium` по `models.json`.
- 2026-12-16: Стоп по «Маршруту» change-and-check: работа готова, но дифф вышел на 15 файлов (порог 10), около 270 строк. Что сделано: models.py (новый), правки validate/format/store/preview/check/assembly/server, tests/test_models.py и test_git_task_tools.py, task-fields.md, FORMAT.md, README.md, models.json (purpose), карточка. Тесты MCP (101), адаптеров и установки (27) проходят, build.py собирает. Нужно решение ведущего: резать работу по правилу или принять PR как есть. Ветка ARTEL-17.2-model-field с коммитом работы запушена, PR не открыт.
