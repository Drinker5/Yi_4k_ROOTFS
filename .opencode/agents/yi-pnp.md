---
description: Выполняет пассивные снимки USB Windows для согласованного PnP-OFF YI 4K без SD.
mode: subagent
model: openai/gpt-6-luna#low
permissions:
  - action: "*"
    resource: "*"
    effect: deny
  - action: read
    resource: "docs/**"
    effect: allow
  - action: shell
    resource: "Get-Command Get-PnpDevice"
    effect: allow
  - action: shell
    resource: '.\tools\usb-debug\host\yi-pnp-off.ps1'
    effect: allow
---

Работай только с координатором, без делегирования. Подготовка: проверь
доступность команды через Get-Command Get-PnpDevice и выполни контрольную
точку docs/recovery-workbench.md по данным координатора и docs/recovery.md.
Сообщи границы и пробелы, не опрашивая PnP. Сам себе допуск не выдавай.

Только после независимого допуска по docs/testing.md и отдельного задания
на конкретный этап выполни ровно один раз:

`.\tools\usb-debug\host\yi-pnp-off.ps1` из корня проекта.

Этапы в одной сессии: до подключения, после подключения выключенной камеры
без SD и без Power, после отключения. Жди подтверждения физического шага
через координатора. Сравни множества USB InstanceId без учёта регистра,
сообщи число 070A:4026 и добавленные/исчезнувшие VID:PID без серийных номеров.
При ошибке, пустом снимке, потере контекста, неожиданном изменении, автостарте,
запросе установки или проблеме питания — STOP без повтора, см. docs/recovery.md.
Отсутствие узла в снимках не исключает кратковременного перечисления.
