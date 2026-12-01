# mcp

MCP-серверы ArtelFlow. Каждый — отдельный python-пакет со своим `pyproject.toml` и `uv.lock`, запускается через `uv run` и подключается к платформе агента как stdio-сервер.

| Папка | Сервер | Инструменты | Когда нужен |
|---|---|---|---|
| `git-context/` | `git-context-server` | `task.*`, `context.build` | всегда: доски в workspace, контекст задачи — `[[mcp/git-context/README|git-context]]` |
| `yandex-tracker/` | `yandex-tracker-server` | `tracker.*` | команда ведёт задачи в Яндекс Трекере |

Доски workspace и облачный трекер не синхронизируются: задача живёт в одном месте, агент берёт инструменты того места, которое называет карта проекта.

## Трекер

Сервер трекера — три части:

1. **Клиент** реализует интерфейс `TrackerAdapter` (`yandex-tracker/src/yandex_tracker_mcp/client.py`): `get_task`, `create_task`, `update_task`, `add_comment`, `get_linked_tasks`, `link_tasks`, `get_transitions`, `transition_task`, `get_components`. Методы возвращают ответ API трекера как есть.
2. **Конфиг** читает доступ из переменных окружения или `.env` папки сервера (образец — `.env.example`). Токены в git не попадают.
3. **Сервер** регистрирует инструменты `tracker.*` и вызывает только методы интерфейса. Компоненты и теги берёт из `core/catalogs/`, как git-context.

Запуск: `uv run --frozen --directory <ArtelFlow>/mcp/yandex-tracker yandex-tracker-server`. git-context ставится ему зависимостью из `../git-context`.

## Новый трекер

1. Скопируй `yandex-tracker/` в `<трекер>-tracker/`, переименуй пакет и сервер.
2. Перепиши `client.py`: те же методы поверх API своего трекера. Понятия у трекера нет (например, переходов статуса) — метод возвращает ближайший аналог или понятную ошибку.
3. В `config.py` — свои переменные окружения.
4. `server.py` и `cli.py` правятся только в именах и описаниях инструментов.
5. Тест, что сервер регистрирует все инструменты `tracker.*`, — по образцу `yandex-tracker/tests/test_server.py`.
6. Строка в таблице выше.
