---
key: ARTEL-21
board: ARTEL
title: 'Оркестрация: workflow цепочки задачи'
status: open
priority: normal
sprint: null
assignee: andrey
role: agile-агент
observers: []
components:
  - Ядро
  - Адаптеры
tags: []
created_at: '2026-12-15'
updated_at: '2026-12-15'
resolution: null
---

## Связи

- [[ARTEL-15]] depends on — собирается из готовых частей
- [[ARTEL-16]] depends on — собирается из готовых частей
- [[ARTEL-17]] depends on — собирается из готовых частей
- [[ARTEL-18]] depends on — собирается из готовых частей
- [[ARTEL-19]] depends on — собирается из готовых частей
- [[ARTEL-20]] depends on — собирается из готовых частей

## Описание

Workflow, по которому основной агент ведёт задачу: классификация, план при необходимости, исполнитель, сверка diff с планом, ревью по классу, итог. Заменяет абзац «Широкое или неоднозначное изменение» в `core/AGENTS.md`.

## Контекст

Карта практик: `docs/research/harness-practices.md` (ARTEL-14).

## Ожидаемый результат

Workflow и скил оркестрации; `core/AGENTS.md` ссылается на него.

## Критерии приёмки

- Workflow и скил собраны из частей ARTEL-15…20.
- `core/AGENTS.md` ссылается на workflow вместо абзаца о широком изменении.
- Пилот на 3–5 задачах.

## Вне scope

- Хуки и граф — следующий этап.
