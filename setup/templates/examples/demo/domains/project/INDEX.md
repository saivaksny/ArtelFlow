# Карта проекта

## Что это

ArtelFlow — правила и инструменты для команды, где задачи делают люди вместе с AI-агентами.

## Стадия

Прототип: вырос из рабочего флоу одной команды, готовится к публикации.

## Язык

Язык задач и документов: русский.

## Задачи

Доска `boards/ARTEL`. Команда — [[domains/project/team|team]], компоненты и теги — `domains/project/values.yaml`.

## Код

Один репозиторий — ArtelFlow. Тесты: `uv run pytest` в `mcp/git-context`, `pytest adapters/tests setup/tests`.

Роли по папкам: `mcp/`, `adapters/`, скрипты `setup/*.py` и `setup/tests/` — backend-разработчик, это код; `core/` и `setup/templates/` — ведущий: инструкции флоу, шаблоны знаний и доска ARTEL. Остальное общее.

## Как код доходит до пользователей

Push в `main`, CI на Ubuntu, macOS и Windows. Пользователь ставит по `INSTALL.md`.

## Не трогать

Пока ничего.

## Ресурсы

```dataview
LIST
FROM "domains/project/resources"
```
