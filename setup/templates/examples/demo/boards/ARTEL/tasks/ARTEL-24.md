---
key: ARTEL-24
board: ARTEL
title: 'MCP: workspace — папка внутри git-репозитория'
status: closed
priority: high
sprint: null
assignee: andrey
role: backend-разработчик
observers: []
components:
  - MCP
tags: []
created_at: '2026-12-15'
updated_at: '2026-12-15'
resolution: fixed
---

## Описание

git-context MCP принимает workspace, который лежит внутри git-репозитория, а не только в его корне. Так ArtelFlow ведёт свою доску ARTEL прямо из демо-шаблона `setup/templates/examples/demo` через MCP, а не правкой файлов.

## Контекст

`KnowledgeRepo.from_default_layout` требует `.git` прямо в папке workspace и отвечает «Knowledge repo is not a Git repository» для демо-доски. Режим `check-cards` перед коммитом берёт пути из `git diff --name-only` от корня репозитория, а складывает их с папкой workspace: на вложенной папке изменённые карточки не находятся.

## Ожидаемый результат

- `mcp/git-context/src/git_context_mcp/knowledge.py`: репозиторий ищется в папке workspace и выше.
- `mcp/git-context/src/git_context_mcp/git_tasks/check.py`: пути изменённых карточек считаются от workspace.
- Тесты на вложенный workspace.

## Критерии приёмки

- Workspace внутри git-репозитория принимается; папка вне репозитория по-прежнему даёт ошибку.
- `check-cards` перед коммитом находит изменённую карточку во вложенном workspace.
- Тесты MCP проходят.

## Вне scope

- Отдельный workspace-репозиторий для ArtelFlow.

## Итог

MCP принимает workspace внутри git-репозитория (PR #4, ревью ок): `knowledge.py` ищет `.git` в папке workspace и выше, `check-cards` перед коммитом считает пути изменённых карточек от workspace (`git diff --relative`). Тесты на вложенный workspace; без правки `check.py` тест падает. Доска ARTEL из демо-шаблона доступна MCP после перезапуска сервера.
