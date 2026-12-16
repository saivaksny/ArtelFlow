# Проверки

Принудительные правила флоу в общем виде. Как скилы: исходник здесь, к платформам подключают адаптеры (`adapters/claude/`, `adapters/git/`). Проверки — обычные скрипты на python без зависимостей.

Проверки — страховка. Основная защита — правила `core/AGENTS.md` и права доступа. Что умеет сервер или платформа, своим кодом не пишется: защищённые ветки — branch protection, запрет команд — права агента.

| Файл | Что делает | Кто подключает |
|---|---|---|
| `risk.py` | читает ресурсы проекта (`domains/project/resources/` workspace) и переводит охват и обратимость каждого действия с вещью в решение по таблице риска: `allow`, `ask`, `deny`; `guarded_rules` — команды действий с решением `ask` или `deny` | `adapters/claude/permissions.py` — в права Claude |
| `error_dump.py` | кладёт сырой дамп ошибки агента в `errors/` ArtelFlow, с `--publish` — коммитит и пушит (`record-error`) | запускает агент |
| `check_cards.py` | перед коммитом: изменённые карточки досок (`git-context check-cards`) и знания — ссылки и ресурсы в `domains/` (`git-context check-knowledge`, по `core/catalogs/knowledge.md`) | `adapters/git/` — pre-commit |

Команды действия (`commands` в строке `actions` ресурса):

- `sudo promote` — начало команды оболочки;
- `mcp__server__tool` — инструмент агента целиком, например MCP с доступом к серверу;
- `branch:main` — ветка; её защищает branch protection на сервере.

Workspace — как у MCP: `ARTELFLOW_WORKSPACE`, иначе поле `workspace` указателя `.artelflow.json` от папки проекта вверх, иначе сам ArtelFlow.

## Новая проверка

1. Скрипт здесь: решение — через `risk.decision`, без знаний о платформе.
2. Адаптер платформы переводит её в механизм платформы: права, хук, CI.
3. Тест — в `adapters/tests/`.
