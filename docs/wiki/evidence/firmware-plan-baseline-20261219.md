# Baseline фиксированного плана анализа — 19.12.2026

Источник — переданный read-only аудит `yi-evidence`,
сессия `ses_d71764b0effemLDt0L1rR1qzkU`. По передаче он рассматривал
HEAD `e67443e` и незакоммиченные child-helper и план в рабочем дереве;
это не утверждение, что эти файлы содержались в HEAD. Аудитор не проверял
все внешние артефакты и ссылки. Таблица ниже сохраняет его переданные
статусы и пробелы, а не является новым исследованием.

Фиксированный [план](../../firmware-analysis-plan.md) содержит 20 задач:
**7 DONE, 8 PARTIAL, 5 OPEN; 7/20 = 35%**. Это только процент
определённых задач плана, не всей прошивки. DONE относится к выбранному
ограниченному контракту, а не всей подсистеме; runtime, полный DCF,
Live и DSP не объявлены завершёнными.

| ID | Статус | Существующее свидетельство | Остаток / граница |
|---|---|---|---|
| INV-01 | PARTIAL | [Карта](../system-map.md) | Единый manifest payload, mapping и исключения ещё не сведены. |
| BST-01 | DONE | [BST](../bootstrap.md) | Только выбранный entry → RAM-copy → handoff; аппаратные входы остаются ограничением. |
| BLD-01 | PARTIAL | [BLD](../bootloader.md) | Байтовое покрытие всех выбранных альтернатив. |
| RTOS-01 | PARTIAL | [RTOS boot](../boot.md) | Полная цепочка инструкций и условий выбранного пути. |
| RTOS-02 | PARTIAL | [Dispatch](rtos-start-dispatch-20261219.md) | Косвенный encoder bridge `0x49 → RPC 14`. |
| RTOS-03 | PARTIAL | [Frame queue](../frame-queue.md) | Все ring edges и producer init в выбранной цепочке. |
| RTOS-04 | DONE | [USB submit](../usb-submit.md) | Выбранные возвраты и wait; runtime completion и доставка не доказаны. |
| MEM-01 | OPEN | [Матрица](../coverage.md) | Для одного буфера нужны ownership, readers, lifetime и синхронизация. |
| DCF-01 | DONE | [DCF](../storage-dcf.md) | Только выбранные slots и caller guards; не весь DCF. |
| DCF-02 | DONE | [Insert](storage-dcf-insert-20261219.md) · [delete](storage-dcf-delete-20261219.md) · [child](storage-dcf-child-cursors-20261219.md) | Только локальные контракты; глобальный lifecycle и ownership открыты. |
| LNX-01 | PARTIAL | [Userspace](../linux-userspace.md) · [модули](../linux-modules.md) | Exact SquashFS provenance и machine-readable inventory aliases. |
| LNX-02 | PARTIAL | [Linux IPC](../linux-live-ipc.md) | Байты и guards каждого заявленного wire edge. |
| LNX-03 | DONE | [Media consumer](linux-live-media-consumer-20261219.md) · [virtual edge](linux-live-vcall-slot74-20261219.md) | Условный статический маршрут; identity, lifetime и runtime не доказаны. |
| IPC-01 | OPEN | [RTOS NetFifo](../netfifo-rpc.md) · [Linux IPC](../linux-live-ipc.md) | Поля, сериализация и ownership конкретной пары сообщений с обеих сторон. |
| FWU-01 | PARTIAL | [Updater](../updater.md) | Байты всех выбранных путей до непрозрачной check-boundary; механизмы защиты не анализировать. |
| ROM-01 | DONE | [ROMFS](../romfs.md) | Конкретный каталог, reader и offsets; не все возможные ресурсы firmware. |
| DSP-01 | DONE | [DSP microcode](../dsp-microcode.md) | Контейнер и staging, не полная ISA или семантика vendor. |
| DSP-02 | OPEN | [DSP OR1K](../dsp-or1k-hypothesis.md) | Различающее свидетельство конкретной vendor-семантики отсутствует. |
| VER-01 | OPEN | [План](../../firmware-analysis-plan.md) | Сохранённое независимое audit evidence согласно полному критерию; простая запись этой таблицы не является самозачётом. |
| DOC-01 | OPEN | [Правила wiki](../README.md#правила-свидетельств) | Датированный аудит всех ссылок и доступности артефактов каждой DONE задачи отсутствует. |

Baseline **заморожен на 7/20**: публикация данной передачи сама по себе
не меняет статусы `VER-01` и `DOC-01`. Новая проверка и изменение статуса
требуют отдельного evidence; остающиеся ограничения не скрываются процентом.
