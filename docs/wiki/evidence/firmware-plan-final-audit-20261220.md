# VER-01: итоговый аудит 18 аналитических строк — 2026-12-20

**Вердикт VER-01: PASS:** ниже сохранена датированная матрица всех строк
INV-01–DSP-02 с условиями DONE, свидетельствами, результатом и конкретным
остатком; расчёт воспроизводится из отдельных вердиктов. Это сопоставление
готовых свидетельств, не новое исследование прошивки и не подтверждение
runtime. Завершение VER-01 учитывается только после сохранения этого файла
и успешной проверки матрицы.

## Метод и границы

Проверены буквальные критерии и точки входа
[плана](../../firmware-analysis-plan.md); для каждой строки перечислено,
что в существующем evidence покрывает условия, либо точный пробел.
Унаследованные DONE обозначены отдельно: baseline-аудит не проверял все
внешние артефакты и ссылки. Переданные независимые raw/hash-проверки
указаны как переданные; этот VER-пакет не пересверял все инструкции или
семантику. Два последующих отдельных независимых зачёта INV-01 и RTOS-01
не выдаются за исходные семь baseline-DONE.

Пять финальных аудитов LNX-01/02, RTOS-03, FWU-01 и IPC-01 использованы в
их фактическом scope. В IPC-01 первоначальный FAIL четырёх строк сохранён;
четыре исправления прошли correctionreview. Отклонённая гипотеза word3
не используется как контрпример. DOC-01 — отдельный результат проверки
ссылок и артефактов, не содержательное ревью. Не выполнялись target,
устройства, эмуляция или исследование механизмов защиты.

## Матрица

| ID | Все условия DONE → существующее свидетельство и предел | Вердикт |
|---|---|---|
| INV-01 | Manifest пути, размеры, SHA-256, происхождение, parent/offset и mapping; перечень сопоставлен со структурными границами и исключениями: [переданный независимый аудит](firmware-inv01-audit-20261219.md), [CSV](firmware-payload-manifest-20261219.csv), [метод и исключения](firmware-payload-manifest-20261219.md). 90 строк, 9/9 срезов по переданному аудиту. Полная история создания marked raw исключена; unknown mapping не runtime. | DONE — отдельный аудит после baseline |
| BST-01 | Точный BST: entry → обе ветви копирования → выбранный handoff, bytes, адреса и условия; неизвестные RAM/аппаратные входы отделены: [BST](../bootstrap.md). Сохранённый экспорт сообщает 302 инструкции и 35 прямых рёбер; предыдущая сверка хешей не равна свежему аудиту всего CFG. | DONE — унаследован baseline |
| BLD-01 | Точный путь, I/O, byte-linked условия, opaque границы и альтернативы до handoff требуются целиком: [синтез](bld-selected-synthesis-20261219.md), [BLD](../bootloader.md). Конкретный пробел — переход от opaque `0x10002358` к primary handoff не установлен; внутренности границы не анализировать. | PARTIAL |
| RTOS-01 | Выбранная boot → RootTask цепь, инструкции, адреса, guards validator/constructor/return и неизвестные runtime/mapping: [ledger и переданный независимый аудит](rtos-boot-guard-ledger-20261219.md), [полный export](rtos-boot-full-export-20261219.md). Opaque calls и сохранность frame — предпосылки, планирование не наблюдалось. | DONE — отдельный аудит после baseline |
| RTOS-02 | Для каждого заявленного ребра `0x49 → encoder → RPC 14` нужны writers/readers/targets/условия или ограниченный контрпример: [синтез](rtos02-author-synthesis-20261219.md). Не установлен и не исключён bridge от command-49/start к trigger/track metadata Linux Create → ReportStatus(1); различие прямых callbacks не исключает асинхронный мост. | PARTIAL |
| RTOS-03 | Для VideoEnc → FIFO → UVC форматы записей и переходы; для всех 11 заявленных рёбер producer/consumer, поля, условия, bytes и непрослеженные связи: [итог](rtos03-final-verification-20261220.md), [ledger](video-frame-contract-ledger-20261219.md). DSP producer, успешность Peek, runtime и completion не утверждаются. | DONE — финальный аудит |
| RTOS-04 | Условия возвратов и сигнала wait object, ветви/raw-точки и возврат 0 без нижней передачи: [USB submit](../usb-submit.md), [evidence](usb-submit-20261219.md). Передана независимая проверка трёх фрагментов, не новый семантический аудит всей функции; доставка/completion неизвестны. Timeout выбранного sender уточнён на `0x64`. | DONE — унаследован baseline |
| MEM-01 | Требуются creator, owner, readers, lifetime и синхронизация одного общего буфера с каждым ownership переходом либо контрпримером: [синтез](mem01-completion-20261219.md), [ограниченный клиент](mem01-netfifo-test-lifetime-20261220.md). Не установлены точный backing/creator и соответствие Linux type-0, удержание до Remove и сквозная coherency; схема не исключена. | PARTIAL |
| DCF-01 | У выбранного default backend для **каждого** slot `+0x20/+0x28/+0x30` заданы target, аргументы, результаты, caller guards, границы и raw-проверка: [20](storage-dcf-callback20-20261219.md), [28](storage-dcf-callback28-20261219.md), [30](storage-dcf-callback30-20261219.md). Проверки raw переданы; runtime selection и полный DCF не доказаны. | DONE — унаследован baseline |
| DCF-02 | Локальные insert/delete/child переходы связей и cursors, условия, raw stores и явные неизвестные lifecycle/ownership: [insert](storage-dcf-insert-20261219.md), [delete](storage-dcf-delete-20261219.md), [child](storage-dcf-child-cursors-20261219.md). Переданные raw-проверки не являются runtime-аудитом; глобальный инвариант не предполагается. | DONE — унаследован baseline |
| LNX-01 | Публикация машиночитаемых ELF/alias manifests и module block; полная повторная сверка состава и полей выбранного rootfs, включая hashes и ссылки: [итог](lnx01-final-verification-20261220.md), [provenance](linux-inventory-provenance-20261219.md). Связь с извлечением основана также на историческом журнале; не проверена идентичность всего дерева или runtime. | DONE — финальная сверка |
| LNX-02 | Frontend Create → daemon IPC: функции, поля, сериализация, guards, результаты и первичные байты каждого из 11 заявленных рёбер: [итог](lnx02-final-verification-20261220.md), [ledger](linux-rpc-contract-ledger-20261219.md). Семантика проверена вручную, bytes отдельно; доставка и динамическое связывание не доказаны. | DONE — финальный аудит |
| LNX-03 | Выбранный Live media-info → Create и virtual slots: record `+0x10→config word0`, callsites и raw, условная factory/session object identity и slots `+0x28/+0x74`: [consumer](linux-live-media-consumer-20261219.md), [virtual edge](linux-live-vcall-slot74-20261219.md). Предыдущие raw-проверки не заменяют новый аудит runtime/guards; lifetime и остальные ветви вне среза. | DONE — унаследован baseline |
| IPC-01 | Конкретная Linux/RTOS Create пара: procedure, XDR и 88-byte application copy, envelope/timer, все исследованные позиции и bounded ownership result/list/Delete и H/table/slot: [итог и correctionreview](ipc01-final-verification-20261220.md), [receiver/kernel](ipc01-receiver-20261219.md), [исправленный ledger](netfifo-cross-system-contract-20261219.md). Исторический FAIL четырёх reader-утверждений сохранён, исправления 4/4 PASS; runtime и полная reclamation не доказаны. | DONE — финальный аудит после исправлений |
| FWU-01 | Точный FW_UP, выбранный ordinary lifecycle channel 0, byte addresses, вызовы, условия и возвраты wrapper/sink до opaque check boundary: [итог](fwu01-final-verification-20261220.md), [ledger](updater-lifecycle-ledger-20261219.md). `a013efa4` не продолжение sink; механизмы проверки/защиты не исследованы. | DONE — финальный аудит |
| ROM-01 | Конкретный каталог, 69-entry manifest и raw-поля, RTOS reader, правило адресации строк и явно неизвестные поля/ресурсы: [ROMFS](../romfs.md), [CSV](romfs-resources-20261219.csv). Сверка raw передана; runtime загрузка и содержимое остальных ресурсов не доказаны. | DONE — унаследован baseline |
| DSP-01 | Конкретный DSP-контейнер: четыре payload offsets/sizes, bounds и ARM loader/staging; неизвестные ISA, DSP runtime base и границы кода указаны: [DSP](../dsp-microcode.md), [CSV](dsp-resources-20261219.csv). Историческая raw-сверка не является декомпиляцией DSP или доказательством выполнения. | DONE — унаследован baseline |
| DSP-02 | Для одной выбранной кодировки нужны mask/value, operands, register/flags/memory/control effects либо различающее опровержение с bytes, offsets, условиями и уверенностью. [Решение по публичному кандидату](dsp02-public-source-admission-20261220.md) и [shipped object](dsp02-shipped-object-admission-20261220.md) такого свидетельства не дают; новый пакет без различающего evidence не допущен. | OPEN |

## Расчёт и артефакты

До сохранения этого файла проверка посчитала из 18 строк:
**14 DONE + 3 PARTIAL + 1 OPEN**. Отдельный
[DOC-01 PASS](doc01-final-verification-20261220.md) даёт **15 DONE / 20 =
75%**, при VER-01 ещё OPEN. После сохранения этой матрицы и успешной
проверки её 18 ID/порядка/ссылочных входов VER-01 учитывается отдельно:
**16 DONE / 20 = 80%, 3 PARTIAL, 1 OPEN**. Это только фиксированный план,
не процент всей прошивки; нет заявления о 20/20.

Машиночитаемые `audit-input.json`, `audit-table.json/csv`,
`document-manifest.json`, `plan-snapshot.md`, `checkresults.json`,
скрипт `check.py`, команды и журналы сохранены в
`F:\TEMP\opencode\yi-preserved-20261219\firmware-plan-final-audit-20261220\`.
Скрипт извлекает критерии из снимка текущего плана, проверяет 18 уникальных
ID и наличие указанных evidence, считает статусы из строк и добавляет
VER-01 только при наличии этой полной датированной таблицы. Проверка
наличия и хеширование **документов** не являются новым анализом бинарников.
Фактические результаты, ошибки и exit сохраняются в `checkresults.json`
и журнале; план и иные сводки этим файлом не изменяются.
