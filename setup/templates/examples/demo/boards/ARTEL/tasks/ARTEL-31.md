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

## Связи

- [[ARTEL-32]] relates — шаг родителя (read: required)
- [[ARTEL-32.1]] depends on — Codex подключается записью реестра с runner codex

## Описание

Дать ведущему в Claude Code отдавать карточку исполнителю на Codex CLI, чтобы рутина (исследования, разбор выдач, черновики, код по готовой карточке) шла по подписке Codex и не тратила лимит Claude. Сейчас адаптер adapters/codex ставит ArtelFlow в сам Codex (Codex как ведущий), а передачи из Claude в Codex нет.

## Контекст

Запрос оператора 21.12.2026: «подключить субагентов из Codex, чтобы не тратить лимиты одной подписки».

Факты 21.12 на машине оператора: codex-cli 0.177.4 стоит и авторизован; модель по умолчанию в ~/.codex/config.toml — gpt-6.2-sol; ArtelFlow в Codex не установлен (нет блока в ~/.codex/AGENTS.md и скилов в ~/.agents/skills). Неинтерактивный запуск — `codex exec` (флаги -m, -s/--sandbox, -C/--cd, --json). adapters/codex/models.json называет gpt-5.5 / gpt-5.4 / gpt-5.4-mini — устарело.

Опора: core/workflows/hand-off.md (исполнитель получает только ключ и фразу «Прочитай core/agents/executor.md и выполни»), adapters/codex/install.py (установка ArtelFlow в Codex), core/catalogs/models.json (уровни).

Решено с оператором 21.12.2026: ведущий запускает `codex exec` сам через shell в фоне, без субагента-обёртки на Claude — обёртка тратила бы лимит Claude; ревьюер остаётся на Claude — проверка другой моделью, чем писала.

## Ожидаемый результат

Codex выполняет команды в своей песочнице на Windows. Скрипт adapters/codex/run.py <ключ> --executor <id> [--workspace]: берёт запись исполнителя с runner codex из реестра машины ARTEL-32 (модель или профиль), собирает ту же фразу, что hand-off даёт субагенту, запускает codex exec в папке проекта и кладёт отчёт исполнителя в файл, путь печатает. Пример реестра с исполнителями Codex.

## Критерии приёмки

- Первым делом: codex exec на машине оператора в песочнице читает файл и выполняет git log; не выходит — стоп к оператору с вариантами (оболочка не из WindowsApps, sandbox elevated, WSL).
- adapters/codex/run.py запускает codex exec с моделью или профилем записи реестра, без запросов подтверждения (approval_policy never) при включённой песочнице; отчёт исполнителя — в файле; код выхода отличает успех, отказ исполнителя и сбой запуска (Codex не найден, не авторизован, лимит).
- Пример реестра: исполнители Codex с моделями, доступными в подписке оператора, уровни подтверждены оператором; устаревший adapters/codex/models.json приведён в соответствие.
- core/workflows/hand-off.md: команда запуска для runner codex — на месте, оставленном ARTEL-32.2; плагин пересобран build.py.
- install.py --check в рабочем проекте оператора проходит: ArtelFlow установлен в Codex, исполнитель на Codex видит те же скилы и MCP git-context.
- Тесты в adapters/tests: сборка команды из записи реестра, без реального вызова Codex.
- Пробный прогон: одна настоящая карточка рабочего проекта оператора выполнена Codex по run.py и принята ведущим по её критериям.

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

- 2026-12-21: Задача стала шагом ARTEL-32: модель Codex берётся из записи реестра исполнителей, общий выбор и текст hand-off — ARTEL-32.1 и 32.2. Добавлена проверка песочницы первым критерием: пробный codex exec 21.12 в sandbox read-only на Windows не запустил ни одной команды (CreateProcessAsUserW 5, pwsh из WindowsApps, sandbox = unelevated). Решение оператора 2026-12-21.
- 2026-12-21: Разбор песочницы 2026-12-21. Причина: unelevated-песочница не запускает pwsh.exe из WindowsApps (псевдоним Store), issues openai/codex #18937, #34872; PowerShell 7 MSI на машине нет, WSL Ubuntu есть, Codex в нём не установлен. Проверено: с -c features.prefer_mxc=true (песочница MXC, помечена Codex как under-development) в -s read-only команды выполняются (git log, чтение файла), запись запрещена (Set-Content — отказано в доступе); approval_policy="never" через -c. Варианты: MXC флагом запуска; PowerShell 7 MSI выше WindowsApps в PATH; sandbox elevated (в 0.177.4 у codex sandbox нет подкоманды setup — способ не проверен); WSL. Полный разбор — <ArtelFlow>/local/research/2026-12-21-codex-windows-sandbox.md (локально).
- 2026-12-21: Проверка MXC в workspace-write 2026-12-21 на одноразовом репозитории в local/ (кириллический путь): запись в рабочей папке — да; вне её — отказано; git add/commit — только с writable_roots=[<папка>/.git] (по умолчанию .git защищён); сеть — закрыта по умолчанию, с sandbox_workspace_write.network_access=true работает (pypi 200, git ls-remote); python из WindowsApps не запускается, uv run python — только с UV_CACHE_DIR внутри рабочей папки; чтение вне рабочей папки не ограничено — открылись C:/Windows/win.ini и ~/.codex/auth.json, то есть секреты на диске Codex прочитать может. Для run.py: флаги prefer_mxc, approval_policy never, writable_roots с .git, UV_CACHE_DIR в рабочей папке; открытый вопрос — запрет чтения секретов (в логе MXC есть deny-гранты, настройка не найдена).
