# Подсистемы: результаты и история публикаций

Ниже — сохранённые результаты этапов; статические условия, исторические
проверки и публикации не являются наблюдением выполнения устройства.

Новый офлайн-разбор [USB submit](../wiki/usb-submit.md) и
[переданное свидетельство](../wiki/evidence/usb-submit-20261219.md):
найдены пути возврата 0 без нижней передачи или wait, а также условный
сигнал wait object. Достижимость ветвей из UVC, реальный completion,
descriptor bridge и приём host не доказаны; start contract также открыт.
Три статических фрагмента прошли [независимую сверку](../wiki/evidence/usb-submit-20261219.md#независимая-сверка-трёх-статических-фрагментов);
Unicorn и устройство на этом этапе не запускались. USB-этап опубликован
коммитом `3bd5ae1546d6ecdc910f7e48cc77c493846da5e2`.

[Boot RTOS](../wiki/boot.md): документирована условная статическая цепочка до
RootTask через trampoline; verifier независимо сверил отдельные байты frame
и ветвлений. Фактический выбор задачи, восстановление контекста и полнота
MMU не доказаны. Boot-этап опубликован коммитом
`8dba8202c59399623f07a6a352f08ed375e1dce4`.
[Новый выбранный экспорт](../wiki/evidence/rtos-boot-full-export-20261219.md)
уточняет безусловный BL `0xa03be090` и ошибку 5 при unsigned size `<=0xc7`;
передан PASS байтов и последующий аудит выбранного критерия RTOS-01.
[Ledger guards](../wiki/evidence/rtos-boot-guard-ledger-20261219.md) уточняет:
scheduler может быть достигнут после ошибки создания; RootTask при этом
не считается исполненной. Передан независимый вердикт DONE для выбранной
условной цепи, не для runtime или полноты MMU; baseline 7/20 не изменён.

Офлайн разобран [App_boot_Manager](../wiki/app-boot-manager.md): исправлена
прежняя ошибка об отсутствующем ребре создания; карта entry ограничена,
всего сообщены 113 прямых вызовов. [Каталог библиотек](../wiki/libraries.md):
54 пары, из 41 ненулевой 40 имён совпадают с таблицей, `libapplib.a` не
найдено; callback при отсутствии имени всё равно вызывается, значение
передаваемой записи неизвестно. Вызов не подтверждает успешный старт Linux,
USB или задачи. Уточнение: исследованный callback UVC заполняет build
metadata, а не доказанную регистрацию UVC API; остальные pointer semantics
открыты. [Переданный каталог 113 вызовов](../wiki/evidence/app-boot-manager-20261219.md#переданный-каталог-прямых-вызовов)
сохранён; его наличие не закрывает семантику вызовов.
App boot опубликован коммитом `34904987a36473954bcebb5811d11832f36ca654`.

[UVC class](../wiki/uvc-class.md): статически найден условный registrar → init;
CLEAR STALL при конкретной неизменной callback-конфигурации ведёт к stop
`0xe2001006`, не напрямую к start. Три ограниченных контракта байтов
независимо сверены; runtime и успех видео не доказаны.
[Linux modules](../wiki/linux-modules.md): manifest 36 локальных `.ko`,
независимая сверка без расхождений; загрузка и ABI не доказаны.

Новые локальные результаты: [DCF](../wiki/storage-dcf.md) — helper 0/−1,
игнорирование возврата caller и ограниченные контракты CFS/DCF init;
[next-ID wait/lookup](../wiki/evidence/storage-dcf-search-20261219.md) —
условное сравнение тройки в списке, wait/rescan при совпадении; не file-found.
[Default backend slot +0x20](../wiki/evidence/storage-dcf-callback20-20261219.md)
условно возвращает первое встретившееся значение строго больше unsigned key;
глобальная сортировка и runtime не доказаны.
[Slot +0x28](../wiki/evidence/storage-dcf-callback28-20261219.md) того же
условного backend ищет равный key; возвращаемое слово не доказанный счётчик.
[Slot +0x30](../wiki/evidence/storage-dcf-callback30-20261219.md) условно
ищет child по threshold и обновляет cursors при находке; ноль ограничен
выбранным обходом, сортировка и runtime не доказаны.
[DCF writer +0x08](../wiki/evidence/storage-dcf-insert-20261219.md) условно
сохраняет строгий unsigned-порядок уже корректной первичной цепочки;
глобальный инвариант и runtime не установлены.
[DCF delete +0x0c](../wiki/evidence/storage-dcf-delete-20261219.md) — условный
фильтрованный обход; инвариант child cursors и ownership остаются открыты.
[Child cursor helper](../wiki/evidence/storage-dcf-child-cursors-20261219.md)
имеет описанные условные переходы; глобальный lifecycle не доказан.
[очередь кадров](../wiki/frame-queue.md) — VideoEnc writer → FIFO dispatcher
→ virtual FIFO callback → peek (`+14` адрес, `+18` размер) → отдельная
пятисловная UVC queue (`+0c` размер) → sender. Это условная статическая
цепь, не аппаратный поток; ключевые слова и relative targets сверены.
[Encoder control](../wiki/encoder-control.md) доведён до vendor Liveview API
и отдельного state callback; [DSP interface](../wiki/dsp-messages.md)
различает state event 9 и bitstream events 4/5.

[IMX377](../wiki/sensor-isp.md): driver table/configure, CSV 56 mode,
символьные payload и поглощение transport error; [slot +0x18](../wiki/evidence/sensor-slot18-20261219.md)
условен, нижнее копирование и runtime не доказаны. [Wi-Fi](../wiki/network-live.md):
task → restart command → RPC. [NetFifo](../wiki/netfifo-rpc.md):
RTOS create identifier; [Linux proxy](../wiki/linux-live-ipc.md) в отдельном
headless-проекте, с постоянными экспортами на F:. Прежний отрицательный
поиск Create caller ограничен тогда распознанными диапазонами.
Позже найден условный [media-info +0x10 → Create word 0](../wiki/evidence/linux-live-media-consumer-20261219.md), без доказательства runtime.
[Условный virtual-edge](../wiki/evidence/linux-live-vcall-slot74-20261219.md)
устанавливает callsite slot `+0x74`; runtime session, lifetime и вызов
остаются неизвестными, полный Live stream не доказан.
[BLD](../wiki/bootloader.md) импортирован отдельно и имеет bounded boot map;
[ledger условий и операндов](../wiki/evidence/bld-conditions-ledger-20261219.md)
остаётся PARTIAL: исходный скрипт оставил 179/196 позиций unknown в
локальной модели; [один movt-барьер уточнён](../wiki/evidence/bld-conditions-ledger-20261219.md#уточнение-def-use-вызова-0x10006860),
а [следующий callee](../wiki/evidence/bld-call-1000686c-20261219.md) не читает
входной `r0` в выбранном теле. Остальные не считаются автоматически
разрешёнными. [BLD branch `0x100068b0`](../wiki/evidence/bld-branch-100068b0-20261219.md)
имеет условную формулу с двумя раздельными результатами чтения; runtime
неизвестен. [Ветвь `0x100068c8`](../wiki/evidence/bld-branch-100068c8-20261219.md)
учитывает третье отдельное чтение, без предположения стабильности.
[Ветвь `0x100068e0`](../wiki/evidence/bld-branch-100068e0-20261219.md)
учитывает четвёртый результат `Q4` отдельно от ARM `r4`.
[SYS branch `0x1000692c`](../wiki/evidence/bld-sys-branch-1000692c-20261219.md)
имеет условный контракт выбранной пары `(1,1)`; runtime RAM неизвестна.
[Аудит выбранных условий BLD](../wiki/evidence/bld-selected-conditions-audit-20261219.md)
дополнен [условными bounds clear-loop](../wiki/evidence/bld-startup-clear-20261219.md);
альтернатива `0x10006b54` остаётся открытой; для `0x10002120` сохранена
[непрозрачная граница](../wiki/evidence/bld-10002120-boundary-20261219.md),
назначение не установлено;
BLD-01 остаётся PARTIAL, без изменения процента плана.
[Итог BLD](../wiki/evidence/bld-selected-synthesis-20261219.md): связь opaque
границы с primary handoff не установлена; ветка остановлена без повтора
микросрезов. Это авторский результат, не финальная проверка.
Пять прежних хешей артефактов независимо сверены. Не закрыты
полный sensor/ISP/DSP, producer/init ring, некоторые косвенные переходы, UI и другие
разделы. Статические пробелы отделены от неизвестных аппаратных исходов
в [coverage](../wiki/coverage.md). Общая цель анализа ещё не закрыта.

Финальная локальная проверка текущего этапа: **34 Markdown-файла wiki,
206 локальных ссылок, 59 heading anchors и 3 line anchors, ошибок 0**.
Оба CSV прочитаны обратно: 245 уникальных ELF-путей и 56 уникальных mode.
`git diff --check` прошёл; эти результаты относятся к рабочему дереву
перед публикацией, не к выполнению прошивки.

Этот объединённый этап опубликован:
`89350ef0fa29f85590af851a9cfd5cc28861c56e`, push успешен, 24 пути.
Следующий локальный [UI-срез](../wiki/ui-settings.md) нашёл menu wrapper и
отдельный командный writer selector 3; это не подтверждает включение UVC
через трёхстрочное меню. Продолжаются общий UI dispatcher, ROMFS-каталог
и отдельный функциональный анализ updater без разбора механизмов защиты.

Последующее уточнение закрывает условный UI dispatch до setter:
Advanced index 44 → L2 object ID → wrapper; сохранён CSV 46
непрерывных именованных menu records и 7 групп. [ROMFS](../wiki/romfs.md):
69 записей, весь CSV независимо сопоставлен raw; strings offsets относятся
к data base, языки 2/3 — placeholders. [BST](../wiki/bootstrap.md):
отдельный headless import, 302 инструкции/35 прямых рёбер, четыре
хеша артефактов пересчитаны. [Updater](../wiki/updater.md): отдельный
headless lifecycle; код проверки пакета и логика обновления остаются
непрозрачными границами. Прямо сверены 34 хеша его артефактов и
четыре self-pointer для линкованной карты; это не runtime proof.
Исследуется формат/архитектура DSP payload, не предполагая, что это ARM.
Общая цель полного анализа ещё не закрыта.

В первой публикации созданы восемь файлов wiki: [индекс](../wiki/README.md),
[покрытие](../wiki/coverage.md), [видеотракт](../wiki/video-path.md),
[карта RTOS](../wiki/rtos-map.md) и её [переданное свидетельство](../wiki/evidence/rtos-map-initial.md),
[карта системы](../wiki/system-map.md), её [протокол](../wiki/evidence/system-map-offline-20261219.md)
и [новое свидетельство dispatch](../wiki/evidence/rtos-start-dispatch-20261219.md).
В матрице 10 областей, во всех остаются открытые вопросы; это не процент
покрытия прошивки. Локальная проверка десяти файлов: 188 ссылок, включая
65 якорей, ошибок нет; это не проверка publisher.
Начальный отчёт Ghidra передан косвенно, raw JSON не сохранён; независимый
хеш локального RTOS совпал с metadata. Verifier воспроизвёл указанные
счётчики inventory и подтвердил исправленный RFS-хеш; границы и источник —
[сверка](../wiki/evidence/rtos-map-initial.md#независимая-read-only-сверка-локальных-файлов).
Это read-only рабочее дерево, не HEAD и не readback устройства.
Полный разбор и готовность firmware не заявлены.
