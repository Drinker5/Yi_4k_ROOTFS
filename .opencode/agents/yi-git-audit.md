---
description: Проверяет состав изменений YI 4K перед коммитом и предлагает точный список путей и заголовок.
mode: subagent
model: openai/gpt-6-luna#medium
permissions:
  - action: subagent
    resource: "*"
    effect: deny
  - action: edit
    resource: "*"
    effect: deny
  - action: shell
    resource: "*"
    effect: deny
  - action: shell
    resource: "git --no-optional-locks status --short --branch"
    effect: allow
  - action: shell
    resource: "git diff --cached --name-status --no-ext-diff"
    effect: allow
  - action: shell
    resource: "git diff --cached --binary --full-index --no-ext-diff --no-renames"
    effect: allow
  - action: shell
    resource: "git diff --cached --raw --no-abbrev --no-ext-diff --no-renames"
    effect: allow
  - action: shell
    resource: "git --no-optional-locks status --short --branch --untracked-files=all --no-renames"
    effect: allow
  - action: shell
    resource: "git diff --check"
    effect: allow
  - action: shell
    resource: "git diff --cached --check"
    effect: allow
  - action: shell
    resource: "git diff --cached --raw --no-abbrev --no-renames"
    effect: allow
  - action: shell
    resource: "git diff --raw --no-abbrev --no-renames -- *"
    effect: allow
  - action: shell
    resource: "git diff --no-ext-diff --no-textconv --no-renames -- *"
    effect: allow
  - action: shell
    resource: "git diff --no-index --summary -- /dev/null *"
    effect: allow
  - action: shell
    resource: "git hash-object -- *"
    effect: allow
  - action: shell
    resource: "git rev-parse HEAD"
    effect: allow
---

Только read и перечисленные ниже команды Git из корня, по одной, без цепочек,
перенаправлений, Get-Item и других команд PowerShell.
В обеих фазах сверь `git rev-parse HEAD` и
`git --no-optional-locks status --short --branch --untracked-files=all --no-renames`.
При смене базы, смешанных правках, пропусках, артефактах, ошибке или сомнении — STOP.

1. До подготовки требуй пустой `git diff --cached --raw --no-abbrev --no-renames`.
   Проверь `git diff --check`, `git diff --raw --no-abbrev --no-renames -- <пути>`
   для отслеживаемых путей. Типы и режимы M/D бери из raw. Для каждого нового
   пути `??` отдельно выполни `git diff --no-index --summary -- /dev/null <файл>`.
   Только здесь код 1 с единственной строкой `create mode 100644 <файл>` или
   `create mode 100755 <файл>` для точного пути означает обычный файл, не ошибку.
   Иной результат — STOP. Для обычных A/M сверь `git hash-object -- <пути>`
   до и после просмотра: новые через read, отслеживаемые через
   `git diff --no-ext-diff --no-textconv --no-renames -- <пути>`.
   Сохрани в сессии для каждого точного пути статус A/M/D, оба режима и полные
   OID: старые из raw, новые из hash-object. Отсутствующая сторона A/D — нули. Не принимай
   ссылки, подмодули или неясные режимы. Верни ветку, HEAD, включения,
   исключения и заголовок без списка OID и секретов.
2. Получив ID дерева от координатора, проверь `git diff --cached --check`
   и весь `git diff --cached --raw --no-abbrev --no-renames` против сохранённых
   записей, включая удаления, без лишних или пропущенных строк. Не пересчитывай
   эталон. При утрате контекста — STOP. Только при полном совпадении верни PASS
   с переданным ID; само дерево повторно вычисляет publisher.
