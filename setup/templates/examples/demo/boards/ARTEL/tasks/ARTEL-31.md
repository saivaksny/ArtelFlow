---
key: ARTEL-31
board: ARTEL
title: 'Исполнитель на Codex: передача карточки в codex exec'
status: open
priority: high
sprint: null
assignee: andrey
role: backend-разработчик
observers: []
components:
  - Адаптеры
  - Ядро
tags: []
created_at: '2026-12-21'
updated_at: '2026-12-21'
resolution: null
---

## Описание

Дать ведущему в Claude Code отдавать карточку исполнителю на Codex CLI, чтобы рутина (исследования, разбор выдач, черновики, код по готовой карточке) шла по подписке Codex и не тратила лимит Claude. Сейчас адаптер adapters/codex ставит ArtelFlow в сам Codex (Codex как ведущий), а передачи из Claude в Codex нет.

## Контекст

Запрос оператора 21.12.2026: «подключить субагентов из Codex, чтобы не тратить лимиты одной подписки».

Факты 21.12 на машине оператора: codex-cli 0.177.4 стоит и авторизован; модель по умолчанию в ~/.codex/config.toml — gpt-6.2-sol; ArtelFlow в Codex не установлен (нет блока в ~/.codex/AGENTS.md и скилов в ~/.agents/skills). Неинтерактивный запуск — `codex exec` (флаги -m, -s/--sandbox, -C/--cd, --json). adapters/codex/models.json называет gpt-5.5 / gpt-5.4 / gpt-5.4-mini — устарело.

Опора: core/workflows/hand-off.md (исполнитель получает только ключ и фразу «Прочитай core/agents/executor.md и выполни»), adapters/codex/install.py (установка ArtelFlow в Codex), core/catalogs/models.json (уровни).

Решено с оператором 21.12.2026: ведущий запускает `codex exec` сам через shell в фоне, без субагента-обёртки на Claude — обёртка тратила бы лимит Claude; ревьюер остаётся на Claude — проверка другой моделью, чем писала.

## Ожидаемый результат

Скрипт adapters/codex/run.py <ключ> [--tier] [--workspace]: собирает ту же фразу, что hand-off даёт субагенту, выбирает модель Codex по уровню задачи из adapters/codex/models.json, запускает codex exec в папке проекта и кладёт отчёт исполнителя в файл, путь печатает. В hand-off — вариант «исполнитель на Codex»: когда выбирать, как запустить, как разобрать отчёт и что делать при сбое.

## Критерии приёмки

- adapters/codex/run.py запускает codex exec с моделью уровня задачи, отчёт исполнителя — в файле, код выхода отличает успех, отказ исполнителя и сбой запуска (Codex не найден, не авторизован, лимит)
- adapters/codex/models.json — модели, доступные в подписке оператора на 21.12.2026, уровни подтверждены оператором
- core/workflows/hand-off.md описывает выбор исполнителя (Claude-субагент или Codex), команду запуска и откат на Claude-субагента при сбое Codex; плагин пересобран build.py
- install.py --check для kvants проходит: ArtelFlow установлен в Codex, исполнитель на Codex видит те же скилы и MCP git-context
- Тесты в adapters/tests: сборка команды и выбор модели по уровню, без реального вызова Codex
- Пробный прогон: одна настоящая карточка доски JOB выполнена Codex по run.py и принята ведущим по её критериям

## Вне scope

- Codex как ведущий — уже покрывает install.py
- Ревьюер на Codex
- Исследователь — ARTEL-25, он использует этот запуск

## Ограничения

- Песочница Codex — workspace-write; сеть включается только задачам, которым она нужна; --dangerously-bypass-approvals-and-sandbox не используется
- Секреты проекта (.secrets/ и пути из правил ресурсов) Codex не читает: запреты — через .codex/rules от install.py
- Контракт исполнителя прежний: вход — ключ задачи, выход — отчёт по core/agents/executor.md; формат карточки не меняется
- Выбор Codex или Claude для конкретной задачи — ведущий; правило по умолчанию в hand-off согласует оператор

## Итог

## Комментарии
