---
key: ARTEL-13
board: ARTEL
title: Обновить версии actions в CI
status: closed
priority: low
sprint: null
assignee: andrey
role: agile-агент
observers: []
components: []
tags:
  - ci
created_at: '2026-12-01'
updated_at: '2026-12-01'
resolution: fixed
---

## Описание

CI предупреждает об устаревании Node 20 в actions/checkout и setup-python.

## Итог

actions/checkout и setup-python — v7, setup-uv — v10.4.0: у setup-uv больше нет плавающего мажорного тега, версия закреплена целиком.
