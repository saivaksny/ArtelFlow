---
key: ARTEL-40.9
board: ARTEL
title: 'Ядро: досье по запросу одним инструментом'
status: open
priority: normal
sprint: null
assignee: null
role: backend-разработчик
model: medium
observers: []
components:
  - Ядро
tags: []
created_at: '2026-12-28'
updated_at: '2026-12-28'
resolution: null
---

## Связи

- [[ARTEL-40]] relates — шаг родителя (read: required)
- [[ARTEL-40.8]] depends on

## Описание

Агент и скрипт спрашивают известное, не видя SQL и базы.

## Контекст

adapters/claude.py:57-65 (--strict-mcp-config, --tools), _trace:154; properties.md: «Досье». Код — D:/агенты/scenarium-0.1, ветка format-0.1. Шаг 9 плана.

## Ожидаемый результат

Task.ask для кода; локальный MCP-сервер (stdio) с одним инструментом для агента; ключ «досье» у роли.

## Критерии приёмки

- Первым делом одним вызовом проверено, что claude с --restricted видит локальный MCP-сервер.
- Доступны только досье своей роли, соединение открыто с mode=ro.
- Вопрос и ответ видны в reads шага.
- Неизвестный или неоднозначный код — ошибка ответа.

## Вне scope

- Поиск по смыслу

## Ограничения

- Без новых зависимостей; иначе вернуть вопрос ведущему
- Команды исполнителю доступны только git и uv run pytest: проверку примеров командой check делай тестом

## Итог

## Комментарии
