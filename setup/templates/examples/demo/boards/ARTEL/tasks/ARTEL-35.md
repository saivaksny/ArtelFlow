---
key: ARTEL-35
board: ARTEL
title: 'Ревьюер-процесс на PR: права на gh и сеть в runner.json'
status: open
priority: low
sprint: null
assignee: andrey
role: backend-разработчик
observers: []
components:
  - Адаптеры
tags: []
created_at: '2026-12-21'
updated_at: '2026-12-21'
resolution: null
---

## Описание

Ревьюер, запущенный через run.py на PR, не может выполнить core/agents/reviewer.md: у Claude в списке прав нет gh pr comment (dontAsk отклоняет без вопроса), у Codex в режиме read нет сети для gh pr view и gh pr diff. Замечание обязательное в ревью ARTEL-32 2026-12-21; вариант оператора — дать ревьюеру права на gh и сеть. Не срочно: в прототипе ревью идёт по коммитам, не по PR.

## Контекст

Отчёт ревьюера — <ArtelFlow>/local/runs/20261221-180454-reviewer-input.md (локально). Код: adapters/run.py (DEFAULT_MODE, режимы), adapters/claude/runner.json (allowedTools по режимам), adapters/codex/runner.json (режимы и сеть); ревьюер — core/agents/reviewer.md, шаги 2–6; запуск — core/workflows/change-and-check.md, шаг 7. Также не проверено, разрешены ли ревьюеру Claude git fetch и git blame.

## Ожидаемый результат

Режим прав ревьюера для PR в обоих runner.json: чтение, git fetch и blame, gh pr view, gh pr diff, gh pr comment, сеть; run.py даёт его агенту reviewer по умолчанию. Запись в файлы и git commit ревьюеру по-прежнему закрыты.

## Критерии приёмки

- Ревьюер на Claude и на Codex читает PR и оставляет комментарий — проверено на одноразовом PR или тестом сборки команды без реального вызова.
- Запись в файлы и git commit в режиме ревьюера отклоняются.
- Тесты adapters/tests проходят.

## Вне scope

- Перенос публикации вердикта на запустившего — вариант отклонён оператором.

## Ограничения

- Контракт запуска ARTEL-32 не меняется.
- Режим обхода разрешений и отключение песочницы не используются.

## Итог

## Комментарии
