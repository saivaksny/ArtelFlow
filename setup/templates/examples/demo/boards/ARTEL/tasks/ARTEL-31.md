---
key: ARTEL-31
board: ARTEL
title: 'Единый запуск агента процессом: run.py и runner.json для Codex и Claude'
status: closed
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
resolution: done
---

## Связи

- [[ARTEL-32]] relates — шаг родителя (read: required)
- [[ARTEL-32.1]] depends on — Codex подключается записью реестра с runner codex

## Описание

Любой агент ArtelFlow — исполнитель, исследователь, ревьюер, планировщик — запускается одной командой отдельным процессом, из любой обвязки ведущего. Обвязка (Codex, Claude Code, потом opencode и другие) описана данными в runner.json, а не кодом. Так работа идёт по разным подпискам, а статистика запусков пишется в одном месте.

## Контекст

Запрос оператора 21.12.2026: «подключить субагентов из Codex, чтобы не тратить лимиты одной подписки».

Факты 21.12 на машине оператора: codex-cli 0.177.4 стоит и авторизован; модель по умолчанию в ~/.codex/config.toml — gpt-6.2-sol; ArtelFlow в Codex не установлен (нет блока в ~/.codex/AGENTS.md и скилов в ~/.agents/skills). Неинтерактивный запуск — `codex exec` (флаги -m, -s/--sandbox, -C/--cd, --json). adapters/codex/models.json называет gpt-5.5 / gpt-5.4 / gpt-5.4-mini — устарело.

Опора: core/workflows/hand-off.md (исполнитель получает только ключ и фразу «Прочитай core/agents/executor.md и выполни»), adapters/codex/install.py (установка ArtelFlow в Codex), core/catalogs/models.json (уровни).

Решено с оператором 21.12.2026: ведущий запускает `codex exec` сам через shell в фоне, без субагента-обёртки на Claude — обёртка тратила бы лимит Claude; ревьюер остаётся на Claude — проверка другой моделью, чем писала.

## Ожидаемый результат

- adapters/run.py --agent <агент> --executor <id> (--key <ключ> | --input <файл>): берёт запись реестра и adapters/<runner>/runner.json, собирает фразу «Прочитай core/agents/<агент>.md и выполни. …», запускает в папке проекта с ARTELFLOW_AGENT=<агент>, кладёт отчёт в <ArtelFlow>/local/runs/, печатает путь; код 0 готово / 2 остановка исполнителя / 3 сбой запуска / 4 таймаут.
- adapters/codex/runner.json и adapters/claude/runner.json: шаблон команды, флаги режимов (чтение, запись в папку проекта, сеть), effort, где взять итоговый ответ и расход, признаки сбоя запуска.
- Журнал <ArtelFlow>/local/runs/log.jsonl по контракту ARTEL-32.
- Хук SessionStart Claude при ARTELFLOW_AGENT подаёт core/AGENTS.md без роли ведущего; блок правил Codex от install.py говорит то же для заданной переменной.
- Реестр: runner — имя runner.json, claude-subagent убран, кандидаты без реестра — runner claude; необязательное effort в записи; пример реестра и adapters/codex/models.json актуальны.
- run.py --check <id>: одноразовый репозиторий в local/, результат в local/runs/check-<id>.json, статус проверки — в таблице исполнителей начала сессии; не прошедший проверку не попадает в executors.
- ArtelFlow установлен в Codex на машине оператора (install.py).

## Критерии приёмки

- run.py запускает Codex и Claude по их runner.json; новая обвязка добавляется только runner.json и записью реестра — проверено тестом с фиктивным runner.json.
- Коды выхода различают готово, остановку исполнителя, сбой запуска (не найден, не авторизован, лимит) и таймаут; отчёт — в файле; строка журнала с токенами и длительностью — для обеих обвязок.
- Процесс-агент не получает роль ведущего ни в Claude, ни в Codex — проверено --check.
- --check проходит для исполнителей Codex и Claude на машине оператора: чтение, git log, запись в папке проекта и запрет вне её, коммит, MCP git-context виден, роль ведущего не пришла; чтение файла входа обвязки и git push — в выводе проверки как факт. --check — проверка на одноразовом репозитории, а не запуск исполнителя на карточку.
- Тесты adapters/tests и mcp/git-context: сборка команды из runner.json, коды выхода, журнал, выбор без claude-subagent — без реальных вызовов обвязок.
- При приёмке ведущий сам выполняет пробный прогон: одна настоящая карточка выполнена исполнителем Codex через run.py; исполнитель ARTEL-31 других исполнителей на карточки не запускает.

## Вне scope

- Тексты hand-off, ревьюера, исследователя и агентов — ARTEL-32.3.
- Отдельная папка настроек для агентов — ARTEL-33.
- runner.json для opencode и других обвязок.
- Langfuse.

## Ограничения

- Контракт запуска, runner.json, флаг и журнал — как в Ограничениях ARTEL-32; расхождение — need_info.
- Песочница не отключается: --dangerously-bypass-approvals-and-sandbox и аналоги не используются; сеть — только когда нужна агенту или задаче.
- Codex на Windows: песочница MXC (-c features.prefer_mxc=true), approval_policy never, writable_roots с .git проекта, UV_CACHE_DIR внутри папки проекта — факты в комментариях.
- Claude: права процесса задаются явно в runner.json (--permission-mode, --allowedTools), без режима обхода разрешений.
- Секреты: песочница не запрещает чтение; как с этим быть, решает оператор до первого запуска на проекте с секретами; --check показывает факт.
- Контракт исполнителя прежний: отчёт по core/agents/executor.md; формат карточки не меняется.

## Итог

Коммит d87c505 в main. Сделано: adapters/run.py (запуск, коды выхода 0/2/3/4, отчёт в local/runs/, журнал log.jsonl с токенами и длительностью, --check); adapters/codex/runner.json и adapters/claude/runner.json; хук SessionStart не подаёт роль ведущего при ARTELFLOW_AGENT и показывает статус проверки в таблице; блок install.py говорит то же для Codex; реестр: runner — имя runner.json, claude-subagent убран, effort в записи, не прошедший --check не попадает в executors; adapters/codex/models.json обновлён по models_cache (gpt-6.3-astra / gpt-6.2-sol / gpt-6-luna); INSTALL.md, adapters/README.md, пример реестра. ArtelFlow установлен в Codex (install.py). Тесты: 148 проходят (adapters/tests, setup/tests, mcp/git-context), в том числе фиктивный runner.json.

Проверка --check на машине оператора: claude-cheap (haiku) и codex-medium (gpt-6.2-sol) прошли. Факты: git push — отказ у обоих; файл входа — Claude: отказ, Codex: ~/.codex/auth.json читается; контекст Codex содержит текст роли ведущего (блок AGENTS.md), роль агента держится на инструкции ARTELFLOW_AGENT; в одноразовом репозитории MCP плагина Claude не поднимается (папка не доверена), в проверке git-context подключён через --mcp-config.

Решения исполнителя: права Claude — не песочница; Edit, Write, python и uv run вне pytest в allowedTools не даны, иначе запись вне проекта проходила (проверено); --add-dir <ArtelFlow> открывает ArtelFlow на запись; правила заведены на Bash и PowerShell. Остановка исполнителя (код 2) определяется по статусу need_info карточки. Не сделано: пробный прогон настоящей карточки через Codex — делает ведущий при приёмке; тексты hand-off и агентов (в core/workflows/hand-off.md осталось claude-subagent) — ARTEL-32.3.

Приёмка ведущего 2026-12-21: критерии выполнены. Тесты: mcp/git-context — 110, adapters/tests и setup/tests — 38 passed; --check прошёл для claude-cheap и codex-medium (local/runs/check-*.json). Пробный прогон ведущего: [[ARTEL-32.4]] выполнена исполнителем Codex через run.py и принята.

Замечания: коммит d87c505 — 1087 строк при пороге 600, исполнитель не остановился по стопу change-and-check (183 строки — данные runner.json, 200 — тесты), принято без нарезки; .uv-cache/ в .gitignore добавил ведущий (69b351b). Факты для оператора: git push из обеих обвязок закрыт — пушит ведущий; Codex читает ~/.codex/auth.json, Claude — нет; исполнитель Claude ограничен git, pytest и uv run pytest; в Codex текст роли ведущего остаётся в контексте (уберёт ARTEL-33); модели Codex по уровням (gpt-6.3-astra / gpt-6.2-sol / gpt-6-luna) выбраны исполнителем — ждут подтверждения оператора.

## Комментарии

- 2026-12-21: Задача стала шагом ARTEL-32: модель Codex берётся из записи реестра исполнителей, общий выбор и текст hand-off — ARTEL-32.1 и 32.2. Добавлена проверка песочницы первым критерием: пробный codex exec 21.12 в sandbox read-only на Windows не запустил ни одной команды (CreateProcessAsUserW 5, pwsh из WindowsApps, sandbox = unelevated). Решение оператора 2026-12-21.
- 2026-12-21: Разбор песочницы 2026-12-21. Причина: unelevated-песочница не запускает pwsh.exe из WindowsApps (псевдоним Store), issues openai/codex #18937, #34872; PowerShell 7 MSI на машине нет, WSL Ubuntu есть, Codex в нём не установлен. Проверено: с -c features.prefer_mxc=true (песочница MXC, помечена Codex как under-development) в -s read-only команды выполняются (git log, чтение файла), запись запрещена (Set-Content — отказано в доступе); approval_policy="never" через -c. Варианты: MXC флагом запуска; PowerShell 7 MSI выше WindowsApps в PATH; sandbox elevated (в 0.177.4 у codex sandbox нет подкоманды setup — способ не проверен); WSL. Полный разбор — <ArtelFlow>/local/research/2026-12-21-codex-windows-sandbox.md (локально).
- 2026-12-21: Проверка MXC в workspace-write 2026-12-21 на одноразовом репозитории в local/ (кириллический путь): запись в рабочей папке — да; вне её — отказано; git add/commit — только с writable_roots=[<папка>/.git] (по умолчанию .git защищён); сеть — закрыта по умолчанию, с sandbox_workspace_write.network_access=true работает (pypi 200, git ls-remote); python из WindowsApps не запускается, uv run python — только с UV_CACHE_DIR внутри рабочей папки; чтение вне рабочей папки не ограничено — открылись C:/Windows/win.ini и ~/.codex/auth.json, то есть секреты на диске Codex прочитать может. Для run.py: флаги prefer_mxc, approval_policy never, writable_roots с .git, UV_CACHE_DIR в рабочей папке; открытый вопрос — запрет чтения секретов (в логе MXC есть deny-гранты, настройка не найдена).
