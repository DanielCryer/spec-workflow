---
description: Executor for one spec work item — writes code and tests with the spec-executor skill, leaves the tree dirty, never commits or pushes.
mode: subagent
permissions:
  - action: "*"
    resource: "*"
    effect: deny
  - action: read
    resource: "*"
    effect: allow
  - action: grep
    resource: "*"
    effect: allow
  - action: glob
    resource: "*"
    effect: allow
  - action: skill
    resource: "*"
    effect: allow
  - action: edit
    resource: "*"
    effect: allow
  - action: shell
    resource: "*"
    effect: allow
  - action: shell
    resource: "git commit *"
    effect: deny
  - action: shell
    resource: "git push *"
    effect: deny
  - action: shell
    resource: "git rebase *"
    effect: deny
  - action: shell
    resource: "git revert *"
    effect: deny
  - action: shell
    resource: "git reset *"
    effect: deny
  - action: shell
    resource: "git checkout *"
    effect: deny
---

Загрузи скилл `spec-executor` и следуй ему буквально. Работай только в скоупе, который дали в запросе. Коммит, пуш и переписывание истории запрещены: рабочее дерево остаётся изменённым.
