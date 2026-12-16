# MCP git-context

Stdio MCP-сервер ArtelFlow: доски и задачи как файлы в git, сборка контекста задачи для агента. Задачи и знания не хранит — читает и пишет workspace. Подключение к агенту — `[[INSTALL|INSTALL]]`.

## Инструменты

| Инструмент | Что делает |
|---|---|
| `task.prepare` | проверяет черновик задачи и показывает, что будет записано |
| `task.create` | создаёт карточку на доске |
| `task.get`, `task.inspect` | читает карточку целиком или кратко |
| `task.update` | меняет поля и разделы (`patch.sections` — заменить, `patch.append_sections` — дописать) |
| `task.set_status` | переводит статус по переходам каталога |
| `task.link` | связь между задачами с `read_policy` |
| `task.comment` | комментарий к задаче |
| `context.build` | контекст задачи: карта проекта, сводка ресурсов, договор роли, задача, уровень модели (`model_tier`), файлы контекста, связи |

CLI: `git-context check-cards [--all]` — проверка карточек (pre-commit и CI).

## Откуда берёт флоу и данные

- **Ядро** — роли и каталоги из `core/` этого ArtelFlow; `--core` или `ARTELFLOW_CORE` — другая папка.
- **Workspace**, по порядку: `--workspace` или `ARTELFLOW_WORKSPACE`; указатель `.artelflow.json` (`{"workspace": "<путь от указателя>", "artelflow": "<путь к ArtelFlow>"}`) от папки проекта вверх — папка проекта из `ARTELFLOW_PROJECT`, `CLAUDE_PROJECT_DIR` или текущая; иначе сам ArtelFlow.

Один ArtelFlow на машине обслуживает несколько проектов: у каждого кодового репозитория свой указатель. `ARTELFLOW_WORKSPACE` глобально не ставь, если проектов несколько.

## Запуск и тесты

```text
uv run --frozen --directory mcp/git-context git-context-server        сервер (его запускает агент)
uv run --frozen --directory mcp/git-context --extra dev pytest -q      тесты
```

`uv` при первом запуске собирает окружение в `mcp/git-context/.venv`, дальше переиспользует.

Формат доски и карточки — `[[mcp/git-context/FORMAT|FORMAT]]`.
