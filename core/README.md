# core

Источник флоу: что агент делает в каждой сессии, в какой роли работает, как думает, какие операции выполняет и какие значения полей задачи допустимы. Агент получает это через адаптер платформы; правится только здесь.

Понятия и почему так устроено — `[[core/CONCEPTS|CONCEPTS]]`: объяснение для людей, правил в нём нет — у каждого правила свой файл, CONCEPTS на него ссылается.

```text
AGENTS.md      ориентация каждой сессии: что происходит, кто ты, куда смотреть; роль ведущего — roles/lead-agent.md
CONCEPTS.md    понятия флоу и зачем они: объяснение для людей, без своих правил
roles/         договоры ролей и их индекс — признаки выбора роли
stances/       стойки: как агент думает в разной работе
workflows/     скилы: пошаговые операции
agents/        агенты, запуск — adapters/run.py: исполнитель, планировщик, ревьюер, исследователь, ревизия текстов
catalogs/      схема задачи для MCP, правила полей и таблица риска; команда, компоненты и теги — в workspace проекта
checks/        принудительные проверки; к платформам их подключает adapters/
```

## Правка флоу

1. Меняй файл здесь. Тексты — по `writing-for-agents`; в ядре только то, что верно для любого проекта (`writing-for-agents`, «Куда класть»).
2. Новый скил или агент — запись в `adapters/claude/manifest.json`; Codex берёт тот же состав.
3. Пересобери плагин: `uv run --no-project adapters/claude/build.py`. `adapters/claude/plugin/` — сборка: руками не правится и в git не хранится. Claude Code помечает версию плагина коммитом ArtelFlow: чтобы `/plugin marketplace update` подхватил правку, закоммить её до пересборки. Сборка останавливается, если `AGENTS.md` и роль ведущего `roles/lead-agent.md` вместе со строкой моделей длиннее 10000 символов: хук подаёт их в каждую сессию.
4. Проверь:

   ```text
   uv run --frozen --directory mcp/git-context --extra dev pytest -q
   uv run --frozen --directory mcp/git-context --extra dev pytest -q ../../adapters/tests ../../setup/tests
   uv run --frozen --directory mcp/yandex-tracker --extra dev pytest -q
   uv run --no-project adapters/claude/build.py
   ```

   То же идёт в CI на Ubuntu, macOS и Windows (`.github/workflows/test.yml`).
5. Изменение поведения MCP — вместе с тестом в `mcp/git-context/tests/`, проверок и адаптеров — в `adapters/tests/`, скриптов установки — в `setup/tests/`.
