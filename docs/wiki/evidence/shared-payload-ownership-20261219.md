# MEM-01: payload, mapping, reader и removal

## Авторский результат и границы

**PARTIAL**: исследована конкретная кандидатная межсистемная цепь, но не
доказаны принадлежность выбранного payload области отображения, идентичность
выбранного FIFO и удержание payload до удаления. Runtime и доставка не
наблюдались. Это отличается от ранее ошибочно выбранной
[локальной RTOS-очереди](rtos-local-event-ownership-20261219.md), которая
сама по себе не является общим RTOS/Linux буфером.

## Источники и идентичность

Исходный отчёт, exports, скрипты и журналы:
`F:\TEMP\opencode\yi-preserved-20261219\mem01-shared-payload-20261219\`.
Новые изолированные read-only Ghidra scripts `MemPayloadRtos.java`,
`MemPayloadLinux.java`, `MemPayloadReaders.java` завершены с exit 0.
Linux ELF Ghidra base `0x10000`; адреса анализа не являются наблюдёнными
runtime-адресами. RTOS map `a0100000..a0824f67`, imageBase 0 — метаданные.

Идентичности из прежних manifest, без нового хеширования: stock
`_part_lrtos.a9s` SHA-256
`c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141`,
stock `_part_lnx.a9s`
`d2a56ebe33f42866466b37b4a8ac29cf79a5c60c035ea776c431567ddeec1f7f`;
отмеченный RTOS
`38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`
не является stock. Stock-rootfs: liveMediaServer
`12ea459be057d8de91b5620495a63fee7bd12818cef4a43a6a8a48e0decbe916`,
libambanetfifo
`5bf43e501be9bddea62b89724c2fa74fd5251f6a4097f8a279a139f1d37ae090`,
libambamem
`e5196b2aceb9a78436e37dad055bff077299415e55822148b1a8887db5197e39`.

Сохранённое сравнение stock raw с marked Ghidra сообщает ноль различий
для выбранных экземпляров инструкций: 44 Peek handler, 103 Peek, 17 Remove
handler, 229 Remove, 580 Write, 25 cache-wrapper и 10 producer-prologue.
Это **сравнение ограниченных окон**, не равенство образов, всех функций,
данных или зависимостей. Cache helper lower body и другие зависимости не
сопоставлены; producer switch отдельно виден в stock raw disassembly.

## Кандидатное отображение type 0

Linux `AmbaNetFifo_init` запрашивает `AmbaMem_mmap(0,&delta)`.
Сохранённый export libambamem показывает `/dev/amba_heapmem`, ioctl с
тройкой и `mmap64`; при действительном успешном mmap
`delta=mapped_base−triple[0]`. Один нулевой return не доказывает успех:
ветвь `MAP_FAILED` также возвращает 0, не заполнив output.

Сохранённый stock Linux driver получает type-0 ответ ioctl в порядке
VA, PA, size; отдельный mmap-запрос снова получает type 0, требует равную
размеру VMA длину и передаёт `PA>>12` в remap. Два запроса отдельно:
равенство их ответов здесь не обеспечено. Stock RTOS LinkCtrl command 6
возвращает descriptor type 0 `{V,H,S}`; ранее использованная fixture
VA-to-PA не доказывает фактический MMU.

При одинаковых descriptor обоих запросов, успешном mapper и включении
`[A,A+N)` в `[V,V+S)` пользовательский адрес
`P=A+(mapped_base−V)` имеет offset `A−V`. Совпадение backing дополнительно
требует активного RTOS translation `A → H+(A−V)`. Принадлежность
конкретного A и эта трансляция пока не показаны; численные runtime
`A,N,V,H,S` и delta не заявляются.

## FIFO, чтение payload и Remove

* Stock A32 window `a046cae4..cb7c` читает producer `input+0x18` как A,
  `input+0x24` как N и помещает их в descriptor `+0x14/+0x18` перед
  `a0452254`. Это descriptor адреса и размера, не происхождение allocator
  или физической области.
* FIFO writer копирует descriptor; Peek `a0451960` выбирает entry с шагом
  `0x20`, handler `a0478e4c..e64` выдаёт A,N и вызывает `a04987f0(A,N)`.
  Совпадение данного producer FIFO с конкретным Linux Create/Peek handle
  остаётся условным. IPC переносит descriptor, не payload.
* Linux `AmbaNetFifo_PeekEntry` использует A и delta для P, а Live event
  передаёт descriptor registry callback. На выбранной регистрации
  `FUN_00015bc4` записывает `000152cc` в node `+0x1c`. При сохранности
  node, обычной не-sentinel ветви и отсутствии optional transform цепь
  `000152cc → 00016e74 → 00016f44` передаёт в `memcpy` сегмент P,N.
  Положительный N, достаточная ёмкость, валидные P/N, нужные guards и успех
  вызова — условия; optional transform может заменить указатели/длины.
* После возврата callback Linux вызывает `AmbaNetFifo_RemoveEnrty(handle,1)`.
  Proc8 handler `a0478f20` условно вызывает `a0451c94`: при нормальных
  guards тот под FIFO locks очищает `count*0x20` байт descriptors,
  продвигает read counter и может поставить notification. Эффективный count
  может быть уменьшен до доступного. Это удаление descriptor и продвижение
  cursor, **не free payload и не гарантия его удержания producer**.
* `a04987f0(A,N)` перед Peek reply содержит barriers и 32-byte-line
  cache maintenance. [Последующая raw-сверка](mem01-cachemap-20261219.md#rtos-raw-инструкция-важнее-имени-decompiler-intrinsic)
  уточнила: ordinary branch `c7,c14,1` — clean+invalidate, не только
  invalidate, несмотря на имя decompiler intrinsic. Другая конфигурационная
  ветвь содержит дополнительные clean/address conversion. Этого недостаточно для полного end-to-end
  cache-coherency контракта; FIFO locks и Linux mutex не доказывают payload
  lifetime.

## Два конкретных блокера MEM-01

1. Установить allocator/ring producer `input+0x18`, включение
   `[A,A+N)` в точный type-0 `{V,H,S}`, соответствие двух отдельных ответов
   ioctl/mmap и активную трансляцию `H+(A−V)`. Сейчас есть условная формула,
   не доказанное равенство backing конкретного payload.
2. Связать FIFO этого producer с конкретным Linux Create/Peek handle и
   установить правило producer retention/reuse payload до успешного Remove,
   включая применимую coherency. Очистка 32-байтного descriptor не является
   освобождением или доказательством неизменности payload.

Stock/marked различия и нижние зависимости ограничены сравнёнными окнами;
отсутствие runtime само по себе не препятствует условному статическому
контракту, но не заполняет эти пробелы. В исходнике описана возможная
будущая синтетическая проверка, **не выполнявшаяся и не назначаемая**.
Новых тестов, ревью, пересчёта хешей или работы с устройством при переносе
не было.
