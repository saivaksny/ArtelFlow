# Адаптер git

Подключает проверку карточек `core/checks/check_cards.py` как git pre-commit: изменённая карточка доски, которая не проходит `git-context check-cards`, не попадёт в коммит. Работает с любым агентом и с людьми. Та же проверка идёт в CI workspace.

```text
uv run --no-project adapters/git/install.py <workspace>
```

Установщик ставит `core.hooksPath` на `adapters/git/hooks/`, поэтому хук обновляется вместе с ArtelFlow и не копируется. Если у репозитория уже есть свои хуки, установщик их называет и ничего не меняет.

Защищённые ветки (`branch:` в `guarded` ресурса) локальным хуком не проверяются: их защищает branch protection на сервере.
