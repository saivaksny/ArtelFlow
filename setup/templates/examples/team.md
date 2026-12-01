# Команда

Заглушка-пример: команда небольшого сервиса. Формат такой же, как у
`domains/project/team.md` в workspace; значения не копируй.

Один блок `yaml` на человека, его читает MCP: `id` идёт в `assignee` и `observers`
карточек, `roles` — значения из `core/catalogs/task-catalog.yaml`. Текст после блока —
зоны и когда звать наблюдателем, его читает агент.

## Мария Пример

```yaml
id: maria
display_name: Мария Пример
tracker_login: maria-example
roles:
  - backend-разработчик
  - devops-инженер
```

Зоны: API, база, выкатка.

Наблюдатель: задачи, которые меняют контракт API или схему базы.

## Олег Пример

```yaml
id: oleg
display_name: Олег Пример
roles:
  - frontend-разработчик
```

Зоны: веб-клиент.

Наблюдатель: задачи, которые меняют экраны или пользовательские сценарии.

## Бот трекера

```yaml
id: tracker-bot
display_name: Бот трекера
type: technical_user
```

Технический пользователь: от его имени пишет интеграция. В `assignee` и `observers`
не ставится.
