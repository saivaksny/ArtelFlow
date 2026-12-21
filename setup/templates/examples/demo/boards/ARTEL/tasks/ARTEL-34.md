---
key: ARTEL-34
board: ARTEL
title: 'Секреты для агентов-процессов: профили разрешений Codex и запреты чтения Claude'
status: open
priority: low
sprint: null
assignee: andrey
role: backend-разработчик
observers: []
components:
  - Адаптеры
  - Установка
tags:
  - risk
created_at: '2026-12-21'
updated_at: '2026-12-21'
resolution: null
---

## Связи

- [[ARTEL-32]] relates — проверка профилей разрешений — комментарий ARTEL-32

## Описание

Агенты, запущенные через run.py, сейчас могут читать секреты: Codex — любые файлы на диске, включая ~/.codex/auth.json; Claude — .env внутри проекта (Read разрешён). Закрыть чтение секретов списком: общий по умолчанию в ArtelFlow плюс свой у проекта. Не срочно: пока агенты работают в проектах без секретов на диске.

## Контекст

Проверка 2026-12-21 — комментарий ARTEL-32: профиль Codex с extends = ":workspace", ".git" = "write" и deny для "**/.env", ".secrets/**" и точных путей вне проекта закрывает их чтение на MXC, git, uv и запись работают; codex exec принимает профиль через -c default_permissions="<имя>" и слой -p <слой>; -s отключает профили. Синтаксис — https://learn.chatgpt.com/docs/permissions. Код: adapters/codex/runner.json (режимы с -s), adapters/claude/runner.json (allowedTools), adapters/codex/install.py, adapters/run.py (--check).

## Ожидаемый результат

install.py собирает слой ~/.codex/artelflow.config.toml с профилями на режимы (чтение, запись, запись с сетью); runner.json Codex выбирает профиль вместо -s; runner.json Claude запрещает чтение секретов; список — общий по умолчанию и secret_paths проекта в domains/project/values.yaml; --check проверяет, что поддельный секрет не читается.

## Критерии приёмки

- --check для исполнителей Codex и Claude: поддельные секреты в проекте и вне его и файл входа обвязки не читаются; запись, git commit и тесты работают; не закрыт секрет — проверка не пройдена.
- Личный ~/.codex/config.toml оператора не меняется.
- Тесты без реальных вызовов обвязок: сборка слоя и команд из списка секретов.

## Вне scope

- Хранение и доставка секретов проекта.
- Отдельная папка настроек агентов — ARTEL-33.

## Ограничения

- Контракт запуска ARTEL-32 не меняется.
- Песочница не ослабляется относительно текущей: профили наследуют встроенные :read-only и :workspace.
- Проверки — только на поддельных секретах, настоящие файлы входа не читаются и не выводятся.

## Итог

## Комментарии

- 2026-12-21: Из ревью ARTEL-32 2026-12-21: adapters/claude/runner.json передаёт --add-dir <ArtelFlow>, и исполнитель Claude в режимах write и write-net может писать во всю папку ArtelFlow — свой runner.json, local/executors.json, local/runs/check-*.json (подделать допуск). Запись туда нужна только исследователю (local/research/). Сузить в этой задаче; заодно проверить, нужен ли --add-dir для чтения core/agents/<агент>.md при Read без ограничения пути.
