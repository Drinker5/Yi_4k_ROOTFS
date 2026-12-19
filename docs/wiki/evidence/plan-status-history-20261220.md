# История уточнения статусов плана

Это история решений, **не текущая очередь работ**.
Актуальные статусы и буквальные критерии — в
[реестре 20 задач](../../firmware-analysis-plan.md);
порядок продолжения — в [отдельном плане](../../analysis-next.md).

## BLD-01

[Остаток BLD-01](bld-selected-synthesis-20261219.md):
связь opaque границы с primary handoff не установлена. По авторскому
результату ветка остановлена; статус PARTIAL, без изменения критерия DONE.

## RTOS-02

[Остаток RTOS-02](rtos02-author-synthesis-20261219.md):
происхождение trigger и track metadata Linux Create от encoder/start по
`0x49` не установлено и не исключено ограниченным контрпримером. Различие
прямых callbacks не исключает асинхронный мост; авторский статус PARTIAL.

## MEM-01

[Исходный остаток MEM-01](shared-payload-ownership-20261219.md):
не были доказаны (1) allocator/ring и принадлежность payload type-0 mapping с
нужной трансляцией и (2) identity FIFO handle и удержание producer до
Remove с применимой coherency. Статус PARTIAL, критерий DONE не изменён.

Последующее [продолжение MEM-01](mem01-completion-20261219.md)
установило условные allocator/ring → type-0 и software translation,
а также Remove → base callback → consume. Прежний перечень выше описывает
исходный остаток: актуальный блокер — правило DSP reuse/retention и полная
coherency, а не отсутствие уже найденных writers. Активный MMU и runtime
не наблюдались; задача остаётся PARTIAL.

Последний ограниченный [клиентский тест](mem01-netfifo-test-lifetime-20261220.md)
добавил локальный контракт Peek → использование → Remove, но не DSP retention.
Расширение этого направления остановлено.

## RTOS-03 и RTOS-04

Последующий RTOS-03 уточнил [аргумент USB submit](usb-submit-20261219.md#caller-и-аргументы)
с `0x100` на `0x64`; прежний RTOS-04 DONE автоматически не отменяется:
его критерий относится к ветвям возврата и сигналу, не к этому числу.

## IPC-01: прежнее решение

Автор [межсистемного evidence](netfifo-cross-system-contract-20261219.md)
считал задачу COMPLETE_PENDING. Координатор оставил **PARTIAL**:
контрпример исключал гипотетическую трактовку word3 как передаваемого
callback-адреса, а не устанавливал несовместимость реальной пары.
Сопоставлены отдельные поля, условное копирование до libc и normal
Create → Delete; оставались межсторонняя сериализация и ownership
исследованных позиций. Критерий не требует доказательства runtime
или жизненного цикла всех ресурсов.

## IPC-01: последующее решение

Прежнее отклонение callback-контрпримера сохраняет силу.
Новый [receiver/kernel ledger](ipc01-receiver-20261219.md)
закрыл иной, реальный пробел: target Linux netlink → RPMsg → RTOS receiver
связывает 88-byte application copy с proc2 input; служебный timer изменяется
отдельно. Исследованные ownership-позиции ограничены Linux result/list/Delete
и RTOS H/table/условным очищением slot. Критерий выбранной пары учтён как
**COMPLETE_PENDING**, без утверждения runtime delivery, полной reclamation
или независимого аудита.
