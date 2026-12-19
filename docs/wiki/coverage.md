# Матрица покрытия: начальная выборка

Матрица учитывает только перечисленные здесь области, не все подсистемы
прошивки и не процент исследованного бинарника. «Проверено» означает
ограниченный результат в указанном источнике, а не завершённый аудит.
«Следующее свидетельство» описывает пробел, не поручение на аппаратную пробу.
Таблица ниже сохраняет начальную выборку и исторические направления.
Актуальные допустимые действия и остановленные маршруты —
в [плане продолжения](../analysis-next.md). Формулировки «продолжить» ниже
не разрешают возобновление остановленных BLD-01/RTOS-02 ветвей.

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
не проверял все внешние артефакты и ссылки; на момент baseline VER-01 и
DOC-01 оставались OPEN.

После отдельного [аудита INV-01](evidence/firmware-inv01-audit-20261219.md)
и [аудита RTOS-01](evidence/rtos-boot-guard-ledger-20261219.md#переданный-независимый-аудит-критерия-rtos-01)
подтверждённый счёт того же плана достиг **9 DONE / 20 = 45%**. Он включает
исторические baseline-DONE с указанными ограничениями их аудита, не новую
независимую проверку всех артефактов. 20.12.2026
[итоговая сверка LNX-01](evidence/lnx01-final-verification-20261220.md)
подтвердила его критерий: счёт достиг **10 DONE / 20 = 50%**.
Связь rootfs с образом основана на историческом журнале извлечения;
runtime, ABI и идентичность всего дерева не проверены.

20.12.2026 [итоговая проверка LNX-02](evidence/lnx02-final-verification-20261220.md)
подтвердила статический критерий: счёт достиг **11 DONE / 20 = 55%**.
Содержательный review полей, guards и dataflow выполнен вручную по
существующим экспортам; runtime и доставка не проверены.

20.12.2026 [итоговая проверка RTOS-03](evidence/rtos03-final-verification-20261220.md)
подтвердила выбранный статический критерий: счёт достиг **12 DONE / 20 = 60%**.
Содержательная проверка выполнена вручную по существующим экспортам; runtime,
доставка, успешность Peek, ownership и USB completion не установлены.

20.12.2026 [итог DOC-01](evidence/doc01-final-verification-20261220.md)
подтвердил проверку ссылок и артефактов в указанной локальной границе:
счёт достиг **13 DONE / 20 = 65%**. Проверка GFM-фрагментов выполнена
библиотеками, не по HTML GitHub и не для всего репозитория.

20.12.2026 [итоговая проверка FWU-01](evidence/fwu01-final-verification-20261220.md)
подтвердила ограниченный штатный lifecycle channel 0 до opaque-границы:
счёт достиг **14 DONE / 20 = 70%**. Содержательная проверка ручная;
защитные механизмы не исследовались.

По авторским результатам [LNX-01](evidence/linux-inventory-provenance-20261219.md),
[LNX-02](evidence/linux-rpc-contract-ledger-20261219.md) и
[RTOS-03](evidence/video-frame-contract-ledger-20261219.md) и
[FWU-01](evidence/updater-lifecycle-ledger-20261219.md)
и последующему [IPC-01 receiver/kernel ledger](evidence/ipc01-receiver-20261219.md)
авторский счёт ранее достиг 15/20. [Аудит IPC-01 20.12.2026](evidence/ipc01-final-verification-20261220.md)
выявил четыре ошибочных утверждения о reader RTOS proc 2: `+0x04`, `+0x10`,
`+0x14`, `+0x18`. Авторский зачёт IPC-01 был отозван до исправления и
перепроверки; это не доказательство несовместимости пары. Последующая
[независимая перепроверка 20.12.2026](evidence/ipc01-final-verification-20261220.md#перепроверка-четырёх-исправлений-2026-12-20)
подтвердила все четыре исправления и критерий IPC-01; тогда авторски и
подтверждено было 15/20 = 75%, 0 COMPLETE_PENDING, 3 PARTIAL и 2 OPEN.
20.12.2026 [итоговая матрица VER-01](evidence/firmware-plan-final-audit-20261220.md#матрица)
сопоставила 18 аналитических строк; с DOC-01 и VER-01 текущий счёт
**авторски и подтверждено 16/20 = 80%**, 0 COMPLETE_PENDING, 3 PARTIAL,
1 OPEN. Девять ранее учтённых DONE сохраняют пределы своих прежних аудитов;
пять последующих аудитов не переименовывают эти проверки в новые.
Исторический baseline 7/20 не изменён;
sensor slot не добавляет отдельную задачу.

[Локальный разбор очереди](evidence/rtos-local-event-ownership-20261219.md)
сохраняет полезное свидетельство копирования 16 байт, но выбор этой очереди
для межсистемного MEM-01 был ошибочным: общий RTOS/Linux буфер не показан.
Этот локальный результат сам по себе не закрывает MEM-01; runtime и полный
локальный lifetime не установлены. Последующее
[payload evidence](evidence/shared-payload-ownership-20261219.md) переводит
MEM-01 в PARTIAL: остались привязка producer allocator/ring к type-0 mapping
и физической трансляции, а также identity FIFO handle и retention payload
до Remove. Очищение descriptor не доказывает освобождение payload.

Этот перечень — **исходный остаток**, не актуальный список ненайденных
writers: [MEM completion](evidence/mem01-completion-20261219.md)
уточнил allocator/ring, translation и Remove → consume. Текущий блокер —
DSP retention/reuse и полная coherency. Последний
[клиентский тест](evidence/mem01-netfifo-test-lifetime-20261220.md)
добавил локальный порядок Peek → использование → Remove, но не закрывает
этот блокер. Расширение MEM-01 остановлено до нового различающего источника.

Прежний IPC-01 был **PARTIAL** по решению координатора, несмотря на авторский
`COMPLETE_PENDING` в [межсистемном evidence](evidence/netfifo-cross-system-contract-20261219.md):
гипотетическая трактовка callback не является контрпримером несовместимости
реальной пары. Измерены отдельные поля и условный normal Create → Delete;
остаток критерия — межсторонняя сериализация и ownership исследованных
позиций, а не runtime или lifecycle всех ресурсов.

Последующий [receiver/kernel ledger](evidence/ipc01-receiver-20261219.md)
закрыл межсторонний byte-copy path на точных Linux/RTOS образах и сопоставил
исследованные ownership-позиции. После этого авторский COMPLETE_PENDING
отозван: [итоговый аудит](evidence/ipc01-final-verification-20261220.md)
нашёл четыре ошибочных reader-утверждения; после их исправления независимая
перепроверка дала PASS, IPC-01 теперь DONE. Runtime, все holders и полная
reclamation не заявляются.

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
| Кадры / encoder | [VideoEnc → FIFO → UVC queue](frame-queue.md); [worker → DSP API](encoder-control.md); условная [цепь composite callback](evidence/rtos-composite-callback-20261219.md), [очередь события](evidence/rtos-event-10010001-route-20261219.md), [регистрация application](evidence/rtos-app-dispatch-registration-20261219.md), [два callback-пути](evidence/rtos-event-10010001-apps-20261219.md), [команда 0x49](evidence/rtos-command49-selected-field-20261219.md), [источник RPC 14](evidence/rtos-rpc14-source-callback-20261219.md) и [Linux guard](evidence/linux-reportstatus-create-guard-20261219.md); [ARM DSP-message dispatch](dsp-messages.md); ключевые прежние фрагменты независимо сверены. | Связь encoder/start с Linux Create inputs/trigger, runtime выбор и сохранность target, дальнейшие эффекты команды 5 и доставка; внешний writer ring и другие encoder modes. RTOS-02 PARTIAL. |
| Sensor / ISP / DSP | [IMX377 configure](sensor-isp.md), CSV 56 mode и условный [sensor slot +0x18](evidence/sensor-slot18-20261219.md); [DSP-каталог и ARM loader](dsp-microcode.md), [OR1K subset](dsp-or1k-hypothesis.md). | Runtime slot, эффекты нижних wrapper и другие sensor callbacks; vendor cust1/4/5/8, полная ISA/ABI, DSP memory map и control-flow. |
| Сеть / Wi-Fi / Live | [Wi-Fi → RPC](network-live.md); [RTOS NetFifo](netfifo-rpc.md), [Linux proxy Create](linux-live-ipc.md), [receiver/kernel ledger](evidence/ipc01-receiver-20261219.md), условные [media-info +0x10 → Create word 0](evidence/linux-live-media-consumer-20261219.md) и [virtual-edge slot +0x74](evidence/linux-live-vcall-slot74-20261219.md). | IPC-01 DONE после [перепроверки исправлений](evidence/ipc01-final-verification-20261220.md). Runtime identity/session/lifetime, delivery, неизвестные значения O, нижний release и остальные Live stream пути не заявляются. |
| UI / события | [Touch → Advanced/USB → setter и каталог 46 именованных records](ui-settings.md), отдельная команда selector 3; индексы/state различены. | Текущая видимость, остальные UI handlers и runtime nodes; этот menu path не включает UVC. |
| Прочие разделы | [BST slice 302 instructions](bootstrap.md), [BLD boot-path](bootloader.md), [FW_UP lifecycle](updater.md) и его [авторский ledger](evidence/updater-lifecycle-ledger-20261219.md), [ROMFS 69 resources](romfs.md) с reader/strings. Артефакты и CSV сверены в ранее указанных границах. | Внешние RAM/аппаратные входы BST/BLD, другие updater пути, остальные ресурсы/fallback и DSP ISA; граница проверки пакета остаётся opaque. |
