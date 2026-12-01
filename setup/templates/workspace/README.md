# Workspace

Workspace проекта: доски задач и знания о проекте. Правила работы агентов — в ядре ArtelFlow (`core/`), здесь только данные.

Начинать с карты проекта: `[[domains/project/INDEX|карта проекта]]`.

```text
boards/<KEY>/      доска: _meta.yaml, dashboard.md, tasks/ с карточками
domains/           знания по областям; domains/project/ — карта проекта и ресурсы
research/          исследования и сравнения, которые пригодятся дальше
artifacts/         описания внешних файлов: PDF, датасеты, архивы
```

Карточки пишет и читает MCP `git-context`, проверяет `git-context check-cards` — в pre-commit и в CI.
