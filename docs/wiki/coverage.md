# Матрица покрытия: начальная выборка

Матрица учитывает только перечисленные здесь области, не все подсистемы
прошивки и не процент исследованного бинарника. «Проверено» означает
ограниченный результат в указанном источнике, а не завершённый аудит.
«Следующее свидетельство» описывает пробел, не поручение на аппаратную пробу.

| Область | Что проверено | Что неизвестно | Следующее различающее свидетельство |
|---|---|---|---|
| Идентичность RTOS | [087](../experiments/087-rtos-binding-correction.md); [независимый хеш локального 2749r](evidence/rtos-map-initial.md#независимая-read-only-сверка-локальных-файлов) совпал с metadata Ghidra. | Нет readback установленной внутренней памяти; это не проверка всего анализа MCP. | Для конкретного утверждения привязать байты, хеш и источник; наличие readback не предполагать. |
| Boot / отображение памяти | [RTOS boot](boot.md) — выбранная условная цепь; [BLD ledger](evidence/bld-conditions-ledger-20261219.md) — predicates, операнды и уточнение одного вызова; [App_boot_Manager](app-boot-manager.md), [библиотеки](libraries.md). | BLD-01 PARTIAL, остальные аргументы и альтернативы; runtime-выбор задач, полнота MMU, ownership и непрозрачные вызовы. | Продолжить офлайн разбор конкретных неразрешённых обычных операндов; проверить mapping и lifetime выбранных областей. |
| USB mode / UI | [UI menu/settings](ui-settings.md) различает index, state и selector; найден отдельный командный writer selector 3. [UVC class](uvc-class.md) — регистрация/init, выборочно сверены байты. | Runtime selector, выполнение и результат; другие настройки вне рассмотренного UI path. | Условные статические пути отделять от фактического выбора и UI-видимости. |
| UVC callback / REC | [Переданный dispatch](evidence/rtos-start-dispatch-20261219.md): retry `E2001005`, условный вызов callback через RPC 14 и отдельное `D8200001`. | Мост команды `0x49` к RPC 14 через косвенные поля encoder, runtime и фактический start. | При следующем этапе исследовать конкретные косвенные поля encoder и остальные открытые области. |
| FIFO / producer | Парная модель [088](../experiments/088-experimental-uvc-producer.md#парный-отказ-регистрации-fifo) уточнила отказ и retry. | Причина тайм-аутов и достижение sender на камере. | Связь структур и очередей, затем наблюдение результата подписки и готового descriptor в одной сессии. |
| USB payload / форматы | В [084](../experiments/084-video-path.md#воспроизведение-и-выбор-исправления) синтетические кадры проверены на границе подменённого USB; [статический submit](usb-submit.md) имеет пути возврата 0 без нижней передачи или wait. | Достижимость ветвей UVC, completion, descriptor bridge, реальный контроллер и медиа-контракт 082. | Проверить контракты структур и ABI; для runtime нужны отдельное разрешение и коррелированное свидетельство. |
| DirectShow / ПК | [089](../experiments/089-install-2749r.md#единственная-h264-проба-stop): ошибка открытия графа. | HRESULT и состояние графа; причина ошибки. | Достоверные host-ошибки и состояние графа конкретного сеанса; разрешения на повтор нет. |
| Диагностика видео | [090](../experiments/090-video-diag-offline.md) — изолированное ядро; [091 gate](../experiments/091-diagnostic-firmware-baseline.md#единственный-gate-конкретные-пробелы) — FAIL. | Три контракта, ownership, экспорт и корреляция; полезный модуль не собран. | Офлайн-свидетельства ABI start и submit и соответствия descriptor; см. [видеотракт](video-path.md#три-недоказанных-контракта). |
| Linux / RTOS ↔ Linux | [Модули](linux-modules.md): локальный manifest 36 файлов; [userspace](linux-userspace.md): сохранён manifest 245 ELF, 460 ELF-aliases; [RPMsg](../usb-rpmsg-restore.md) — отдельная модель. | Семантика ELF и полного межсистемного маршрута, загрузка и ABI, права владения. | Анализировать конкретные dispatch и структуры; инвентаризацию не выдавать за разбор поведения. |
| Files / Wi-Fi Live | После 2749r владелец сообщил штатное состояние камеры [089](../experiments/089-install-2749r.md). | Files и Wi-Fi Live отдельно не проверены после попытки. | Отдельное свидетельство именно соответствующей функции; текущий этап только офлайн. |

Учтено **10 строк областей**; у всех 10 указан хотя бы один открытый вопрос.
Это счётчик строк этой таблицы, не метрика общего покрытия прошивки.

## Процент выполнения

По требованию владельца отслеживается процент выполнения
[фиксированного плана](../firmware-analysis-plan.md): `100 × DONE / 20`,
где PARTIAL не считается DONE. Переданный [baseline 19.12.2026](evidence/firmware-plan-baseline-20261219.md):
**7 DONE / 20 = 35%**, ещё 8 PARTIAL и 5 OPEN. Это процент ограниченных
задач плана, не функций, инструкций или объёма всей прошивки. Аудитор
не проверял все внешние артефакты и ссылки; VER-01 и DOC-01 остаются OPEN.

После отдельного [аудита INV-01](evidence/firmware-inv01-audit-20261219.md)
и [аудита RTOS-01](evidence/rtos-boot-guard-ledger-20261219.md#переданный-независимый-аудит-критерия-rtos-01)
текущий прогресс того же плана — **9 DONE / 20 = 45%**, 6 PARTIAL и
5 OPEN. Исторический baseline 7/20 не изменён. Sensor slot не добавляет
отдельную задачу и не изменяет знаменатель.

Достоверный **общий процент всей прошивки не определён**: полный инвентарь
и единые критерии для него пока не зафиксированы. Текущие 10 строк матрицы
и статусы фиксированного плана не заменяют эту базу.

## Отдельная очередь статического анализа

Эта очередь расширяет исходную выборку, но ещё не исчерпывает все разделы.
Отсутствие runtime-наблюдения не блокирует доказательство условного
статического контракта; фактическое исполнение остаётся отдельной границей.

| Подсистема | Сохранённое свидетельство | Незавершённый статический контракт |
|---|---|---|
| Хранение / DCF | [Helper и CFS/DCF init](storage-dcf.md), [next-ID wait/lookup](evidence/storage-dcf-search-20261219.md), условные slots [+0x20](evidence/storage-dcf-callback20-20261219.md), [+0x28](evidence/storage-dcf-callback28-20261219.md), [+0x30](evidence/storage-dcf-callback30-20261219.md), [writer +0x08](evidence/storage-dcf-insert-20261219.md), [delete +0x0c](evidence/storage-dcf-delete-20261219.md) и [child cursor helper](evidence/storage-dcf-child-cursors-20261219.md). | Глобальная сортировка и целостность, cursor lifecycle и child ownership, другие writers/deletion, lifecycle и протокол каталога/носителя. |
| Кадры / encoder | [VideoEnc → FIFO → UVC queue](frame-queue.md); [worker → DSP API](encoder-control.md); [ARM DSP-message dispatch](dsp-messages.md), event 9 отдельно от 4/5, queue copy 8/64 байта; ключевые фрагменты независимо сверены. | Внешний writer ring и фактические данные; связь конкретного NetFifo клиента с identifier; другие encoder modes. |
| Sensor / ISP / DSP | [IMX377 configure](sensor-isp.md), CSV 56 mode и условный [sensor slot +0x18](evidence/sensor-slot18-20261219.md); [DSP-каталог и ARM loader](dsp-microcode.md), [OR1K subset](dsp-or1k-hypothesis.md). | Runtime slot, эффекты нижних wrapper и другие sensor callbacks; vendor cust1/4/5/8, полная ISA/ABI, DSP memory map и control-flow. |
| Сеть / Wi-Fi / Live | [Wi-Fi → RPC](network-live.md); [RTOS NetFifo](netfifo-rpc.md), [Linux proxy Create](linux-live-ipc.md), условный [media-info +0x10 → Create word 0](evidence/linux-live-media-consumer-20261219.md) и [virtual-edge slot +0x74](evidence/linux-live-vcall-slot74-20261219.md). | Runtime identity/session/lifetime и virtual invocation, transport и delivery, полный Live stream и остальные поля. |
| UI / события | [Touch → Advanced/USB → setter и каталог 46 именованных records](ui-settings.md), отдельная команда selector 3; индексы/state различены. | Текущая видимость, остальные UI handlers и runtime nodes; этот menu path не включает UVC. |
| Прочие разделы | [BST slice 302 instructions](bootstrap.md), [BLD boot-path](bootloader.md), [FW_UP lifecycle](updater.md), [ROMFS 69 resources](romfs.md) с reader/strings. Артефакты и CSV сверены. | Внешние RAM/аппаратные входы BST/BLD, другие updater пути, остальные ресурсы/fallback и DSP ISA; проверки пакета остаются opaque. |
