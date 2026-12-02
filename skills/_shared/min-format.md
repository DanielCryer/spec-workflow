# Минимальный формат задачи

Читают оба скилла: `spec-light` и `spec-driven-development`. Здесь только то, что есть у любой задачи; остальное — в скилле режима.

## Папка

`<SPECS_ROOT>/tasks/<ID>-<kebab-slug>/` — ID из трекера и короткий латинский slug. Папка не переименовывается: уточнения — в `aliases`. Строка в `TASKS.md` пишется тем же изменением.

## index.md

Начинается с front-matter, тело — карточка. Обязательные поля:

```yaml
---
task: FRONT-9567        # основной ID из трекера
ids: [FRONT-9567]       # все ID папки, включая основной
kind: project           # project | problem | research
status: in-progress     # draft | approved | in-progress | done | cancelled | shelved
created: 2026-12-02
updated: 2026-12-02
---
```

Необязательные: `parent` (эпик из трекера), `repos` (нужны гейту, чтобы резолвить `repo@hash`; в коротком режиме не требуются), `branches`, `pr`, `tags`, `aliases`.

В теле: «Скоуп» — что входит и что намеренно нет; «Открытые вопросы» — единственное место для них; при закрытии — «Итог».

## Строка в TASKS.md

```markdown
| project | FRONT-9567-reactor-load | FRONT-9567 | FRONT-9567 | in-progress | 2026-12-02 |
```

Тип, папка, основной ID, все ID через запятую, статус и дата — те же, что в `index.md`.

## Закрытие

`status: done` и заполненный «Итог» (что сделали, чем закончилось, что осталось) — одной правкой вместе со строкой в `TASKS.md`.
