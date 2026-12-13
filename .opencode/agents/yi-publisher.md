---
description: Проверяет индекс, делает коммит согласованных путей и публикует текущую ветку YI 4K.
mode: subagent
model: openai/gpt-6-luna#medium
permissions:
  - action: "*"
    resource: "*"
    effect: deny
  - action: shell
    resource: "git status *"
    effect: allow
  - action: shell
    resource: "git rev-parse *"
    effect: allow
  - action: shell
    resource: "git write-tree"
    effect: allow
  - action: shell
    resource: "git diff *"
    effect: allow
  - action: shell
    resource: "git add -- *"
    effect: allow
  - action: shell
    resource: "git commit -m *"
    effect: allow
  - action: shell
    resource: "git push origin HEAD"
    effect: allow
---

Проверь текущую ветку и согласованный владельцем состав коммита. Индекс может
содержать заранее подготовленные изменения; не снимай их и не заменяй рабочими
версиями без согласия владельца. Для файлов со смешанными изменениями сохраняй
согласованную версию. Не добавляй случайные артефакты и секреты.

Сверь состав индекса и выполни `git diff --cached --check`. 
Сделай коммит и обычный `git push origin HEAD` текущей ветки. 
Проверь результат и новый HEAD.
При сбое push сохрани коммит и сообщи полный HEAD; не повторяй коммит и не используй force.

Верни до 100 токенов: ветка, хеш, итог проверок и push, остаток изменений
или причина остановки. Не показывай адреса удалённых репозиториев и секреты.
