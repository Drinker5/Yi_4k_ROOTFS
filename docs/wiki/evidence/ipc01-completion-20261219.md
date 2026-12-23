# IPC-01 — завершение анализа выбранной пары Create, 2026-12-19

**Авторский статус: PARTIAL.** Продолжение по точному RTOS image установило
callback/worker handoff и измеренный RTOS input offset, а Linux — хранение
успешного Create result в локальном tracking list и Delete key comparison.
Оно не связало callback source pointer с конкретным Linux `send` address
через транспортный receiver. Контрпример с word3 не является
несовместимостью реальной пары. Статус IPC-01 не повышается.

## Критерий и точные источники

Буквальный критерий [плана IPC-01](../../firmware-analysis-plan.md#реестр-задач):

> Для конкретной пары RTOS/Linux RPC сообщений сопоставить процедуру, сериализацию, поля и ownership. DONE — привязанные к обеим сторонам evidence и явное сопоставление каждой исследованной позиции либо контрпример несовместимости.

Выбрана Linux frontend Create procedure 1 → daemon AmbaIPC program
`0x10000004`, version 1, proc 2 → RTOS registered proc 2 (`a0478820`).
Delete не подменяет пару Create, а используется только как найденное
ownership transition.

* Linux daemon/library: [LNX-02 ledger](linux-rpc-contract-ledger-20261219.md),
  ELF Ghidra base `0x10000`; Linux frontend XDR — 7 u32 / 28 bytes network
  order. Daemon копирует эти значения в offsets 0..24 локального 88-byte
  input; proc 2 получает указатель и длину `0x58`, ответ вместимостью 4.
* Linux AmbaIPC библиотека: первичный export
  `F:\TEMP\opencode\yi-preserved-20261219\ambaipc-ipc01-20261219\final-export.txt`,
  source SHA в export `582916deab395b95355ce0ab741a83d9a515670060eb12b44ef4b53b9057b004`,
  ARM LE, Ghidra base `0x10000`. При нормальном условии выделения/валидного
  буфера `ambaipc_clnt_call` `0x12858–0x12878` копирует input length L
  из caller pointer в B+0x4c и вызывает `nl_send_pkt`; при L=0x58 это
  ровно 88 байт без field-wise swap в этой копии. `nl_send_pkt` `0x12b2c`,
  `0x12b44–0x12b54` передаёт `send` указатель P=B−0x10 и длину L+0x5c,
  то есть 180 bytes: payload `[P+0x5c,P+0xb4)`, preceding bytes 92.
  Это user-space call to imported libc `send`, не доказательство kernel,
  peer framing/interpretation или доставки. Header byte order/semantics
  отдельно не устанавливались. Recv path (`0x12bd8–0x12be0`,
  `0x12be8–0x12bf0`) возвращает recv count minus 0x5c при count >0;
  caller bounded-copies output by min(received,payload capacity). Это не
  подтверждает, что RTOS peer понимает такую оболочку.
* RTOS exact marked SHA-256
  `38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`,
  ARM LE, mapping `a0100000..a0824f67`, offset VA−`a0100000`.
  [RTOS registration/dispatch](../netfifo-rpc.md) связывает program
  `0x10000004`/v1, proc 2 с `a0478820`; точный первичный source —
  `F:\TEMP\opencode\yi-preserved-20261219\ipc01-fifo-constructor-20261219\constructor-export.txt`
  и explanatory ledger [constructor-retention](netfifo-cross-system-contract-20261219.md#уточнение-ambaipc-send-path-и-ownership-edge-переданные-артефакты).
  На RTOS вход P proc2 читает P+0, P+8, P+0xc; значения word1,4,5,6
  не читаются в выбранном entry. Полные 88 байт не сопоставлены как
  receiver structure. Подробное поле-по-полю ограниченное mapping см.
  [cross-system ledger](netfifo-cross-system-contract-20261219.md#сопоставление-полей-каждая-исследованная-позиция).

## Уточнённая RTOS receive-side цепочка

Новый distinct export получен из отдельной копии существующего
`MarkedRTOS` Ghidra project в `Z:\opencode\ipc01-completion-20261219\MarkedRTOSCopy`;
копия исходного RTOS section находится в durable каталоге. Ghidra metadata
SHA совпала с отмеченным source SHA
`38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`,
ARM LE, `a0100000..a0824f67`, imageBase 0 metadata. Первичные результаты
`rtos-dispatch-thread-export.txt`, `rtos-dispatch-route-export2.txt`,
`rtos-dispatch-upstream.txt`, `rtos-threadpool-worker.txt` и script/log
сохранены в `F:\TEMP\opencode\yi-preserved-20261219\ipc01-completion-20261219\`.

* `a03cb054–a03cb05c`: input proc pointer is formed from worker state
  `r5+0x39c`, index is `proc−1`, dispatcher table is loaded with scale 8,
  then called by `blx r3`. RTOS registration sets Create proc2 entry
  `a0478820` at registration table offset `+8`; thus proc2 selects entry 1.
* The containing registered service's callback `a03ca870` stores callback
  argument pointer and length at service state `+0x33c/+0x340`, then signals
  event flag (`a03ca878–a03ca890`). Worker `a03cae84` waits for that event,
  copies from stored source for `length+0x4c` bytes into its local working
  record (`a03caf14–a03caf1c`, corresponding source/copy sequence
  `a03cae48–a03cae58`), and the dispatcher passes `working+0x39c` to
  procedure callback (`a03cb050–a03cb05c`). Therefore the selected proc
  sees the bytes at callback-source `+0x4c`; declared application length is
  carried as the callback length. This is a static callback/worker contract,
  not yet proof where the callback argument pointer came from.
* Service/thread setup: `a03caab4` records proc table/count and the service
  callback state; `a03cb0d4` starts threadpool worker `a03ca6e8` and registers
  `a03ca2c8` as a dispatcher callback. `a03ca2c8` handles message type,
  registered program/version and proc table; `a03c88f8` selects an indirect
  handler through table address `a1797754`. The latter address is outside
  this marked image's mapped range. The code at `a03c88f8` is present and
  exported; its indirect target table contents/caller-supplied receive
  pointer are not established by this image export. The event wait/mutex
  primitives `a03bc4ac/a03bc46c/a03bc4e8` are opaque RTOS APIs, but are
  not by themselves the missing transport decoder.

Linux `nl_send_pkt` sends from `P=B−0x10`, with 16-byte prefix then a
76-byte copied header and application bytes at `P+0x5c`. RTOS service
callback's worker consumes application bytes from callback source `+0x4c`.
Those offsets and lengths are arithmetically consistent **if** callback
source is `P+0x10 (=B)` and length is the same L. No export establishes
that pointer identity/translation, the receiver's byte count semantics,
or how its header is decoded. Hence this correspondence is a conditional
layout match, not a proven cross-system wire edge or compatibility claim.

## Linux result storage → Delete key

Existing Linux daemon export (`daemon-config.txt:406–438,485–516`) shows:
on `ambaipc_clnt_call(proc2)` status 0, the returned 4-byte value is copied
to the frontend result at `0x11bfc`. On a branch where
`SocketSvc_QuerySD(config[3])` is nonzero and `malloc(0x10)` succeeds, the
same returned value is stored in the new tracking record word 0
(`0x11c48–0x11c68`; `puVar2[0]=local_7c`). This is conditional local
tracking, not proof all successful Creates allocate a record.

`AmbaNetFifo_Create` `0x122b8–0x1233c` passes a result pointer to the
frontend RPC stub then returns that stack result to its caller on normal
status. `AmbaNetFifo_Delete` `0x12348–0x12398` copies its argument word
to the input buffer and invokes the delete stub. Daemon Delete handler
`0x11ca4–0x11d54` forwards the incoming word through AmbaIPC proc3
(`daemon-config.txt:169–170`), then compares the same incoming key against
tracking record word0 (`0x11d30–0x11d48`, decompile `0x11cdc` onward).
Thus the Linux static API/result/list/delete-key path is established,
conditionally for the record insertion branch. It does not prove a specific
external caller stores Create return then calls Delete with it; it does show
the API value and daemon key are the same returned value on that branch.
Local record removal helper `0x1150c` remains opaque.

On RTOS, Create stores H in an indexed global pointer table and returns H;
the selected normal Delete handler uses H to reach that table and clears
the slot after conditional release-thunk return and listed field clears.
This identifies the RTOS retained table reference and Delete's removal
boundary. It still does not identify every post-reply holder or prove
reclamation of H/base/callback or card reset.

## Сопоставление позиций и граница сериализации

| Позиция | Linux измерение | RTOS измерение / вывод |
|---|---|---|
| frontend proc / payload | RPC proc 1; XDR 7 u32=28 bytes, network order; decoded values copied to local offsets 0..24 | proxy config совпадает по первым семи 4-byte offsets; нижний AmbaIPC payload copy сырой после caller decode, но endpoint-side decoder/wire parser здесь не прослежен |
| AmbaIPC procedure | daemon calls proc 2 with input length 88/output capacity 4 | registration worker `proc−1`, stride 8 routes proc 2 to `a0478820`; procedure identity statically paired |
| word0 @0 | frontend value copied to buffer+0 | RTOS P+0 identifier |
| word1 @4 | copied | не читается в исследованной proc2 entry; semantics unknown |
| word2 @8 | copied | selector zero/nonzero; nonzero path finds pool candidate by identifier word0 and stores candidate pointer in H+0x10. Исходное word2 не доказано base pointer |
| word3 @12 | copied | только zero/nonzero selector; RTOS rebinds fixed callback `a0479158` либо zero в C+0xc. Client word itself не вызывается как callback; это опровержение гипотезы, не incompatibility пары |
| word4 @16 | copied | не читается в выбранном entry; semantics unknown |
| word5 @20 | copied | не установлен reader в выбранном entry |
| word6 @24 | copied | не установлен reader в выбранном entry |
| tail @28..87 | отправляется в application copy; daemon proc1 behavior/error branch может оставить неизвестные bytes | proc1 output O имеет явные stores в 44 из 60 tail bytes; 16 без store в выбранном теле. O и Linux input — разные буферы/роли; копирование между ними/peer не показано |
| result @0, 4B | status-success output copied to frontend result then XDR u32 boundary | RTOS successful proc2 writes returned object address H to reply. Совпадение семантики reply value вероятно по call path, но низовой byte order/encoding end-to-end не подтверждён |

Итак, подтверждённая сериализация ограничена внешним XDR config и явной
внутрибиблиотечной копией Linux application memory в send buffer. Формат
AmbaIPC envelope, его endian/length fields и соответствующий RTOS transport
receiver отсутствуют в этой исследованной паре; нельзя объявить 88-byte
wire layout или byte-for-byte end-to-end совместимость. Неопределённые
позиции остаются unknown, не трактуются как incompatibility.

## Ownership и порядок сообщений

1. Успешный Linux Create вызывает AmbaIPC proc 2. RTOS proc2 создаёт
   временный C из выбранных значений; constructor выбирает H из pool stride
   `0xf8`, сохраняет H в indexed global pointer table, сохраняет callback
   в H+0xa4, а при nonzero word2 ищет candidate по identifier и сохраняет
   его pointer в H+0x10. Успешный путь пишет H через output pointer, затем
   proc2 записывает H в reply. Это статический retained-reference flow,
   не доказательство ownership transfer или того, кто держит H после reply.
2. При нормальных предпосылках Linux Delete frontend proc2 вызывает
   daemon AmbaIPC proc3 (4-byte input/4-byte output); RTOS registered proc3
   выбирает `a0478cb0`. Для ранее созданного живого H handler вызывает
   `a04514e4`; при active slot и успешных lock/opaque calls, если H+0xa0
   ненулевое, синхронно вызывает thunk `a03bc714` и требует return 0.
   Затем очищаются H+0xa0, H+0x80, H+0xc, H+8 и global table slot; reply
   zero формируется после этих действий и возвратов. Точная ветка условна,
   не распространяется на любую status-zero response.
3. Наблюдавшийся порядок не подтверждает, что сообщение/reply означает
   общий сброс или освобождение карты. H+0x10 и H+0xa4 не очищены в
   выбранном delete body; release implementation opaque, поэтому освобождение
   base/callback/FIFO, quiescence, reuse и окончательное reclamation
   неизвестны. Linux local stack lifetime / tracking-list cleanup не
   устанавливают RTOS ownership. Ошибки, пропажа, дубли, reorder, задержка,
   backpressure, timeout и partial restart не доказывались статическим CFG.

## Различающее свидетельство и ограничения метода

Новый distinct result в рамках пакета — чтение уже сохранённого полного
первичного `final-export.txt` с instruction-level path от input pointer/len
до application `memcpy`, `nl_send_pkt`, libc send call, а также recv/output
path. Это уточняет Linux user-space serialization edge; не повторный экспорт.
Ранее сохранённые точные первичные exports Linux daemon/library, RTOS
constructor/delete и defaultcfg повторно использованы без смены образа,
hash rerun, target execution или изменения общей Ghidra базы.

Инструменты проверены: PowerShell shell доступен; `analyzeHeadless.bat`
доступен; новый отдельный RTOS project и source copy созданы, headless
analysis/export выполнен. Начальная попытка BinaryLoader без loader-specific
base option завершилась ошибкой; затем проект создан с `-loader-baseAddr`
и точный image SHA подтверждён Ghidra metadata. Для RTOS transport остается
конкретное ребро: `a03ca870(param_2,param_3)` → источник callback arguments
из receive/transport extraction. Регистрация callback статически найдена,
но вызов callback через внешнюю dispatch table/входные pointer normalization
не прослежен до Linux `P`; offset-match выше условен. Не остановка на
отсутствии тела старого экспорта: тела worker, service dispatcher и
registration были получены в новом проекте. Остановка — at indirect handler
table `a1797754` outside image mapping / callback source producer not in
established path. This is bounded evidence, not proof code is globally absent.

## Требования к реализациям RTOS и Linux (контракт-проект, не вывод о текущем коде)

* Зафиксировать versioned, bounded wire schema: exact byte order, header
  size/fields, payload length, field widths and signedness, validation,
  maximum lengths and canonical response encoding. Не экстраполировать
  Linux XDR network order на AmbaIPC payload; явно конвертировать на границе.
* Определить последовательность и подтверждения: request id + session/
  generation, reply correlated to request, duplicate semantics, explicit
  accepted/completed states. Timeout/transport error означает unknown outcome,
  не release/rollback; retries идемпотентны либо сервер дедуплицирует.
* RTOS должен явно владеть объектом H и каждым удержанным base/callback
  reference; define retain/release points, callback quiescence barrier,
  stale-generation rejection, resource exhaustion behavior. Delete ack
  означает только точно определённую фазу; отдельное release-complete ack
  требуется лишь если API обещает reclamation. Ни request/reply сам по себе,
  ни success code не означают общего сброса.
* Linux должен держать input/output buffer валидными до документированной
  copy/completion point, проверять bounded lengths/partial reply, не читать
  неинициализированный result при ошибке, хранить opaque handle отдельно
  от identifier, и переживать daemon/RTOS restart через generation handshake
  без повторного освобождения чужой generation.
* Вне критериев текущего статического плана возможны будущие контрактные
  модели ordering/retry/timeout/buffer-full/partial restart; если они будут
  построены отдельно, их входы/выходы должны быть явно помечены simulated,
  не hardware observation. Эти предложения не являются обязательствами
  IPC-01 и здесь не выполнялись.

### Возможные будущие модельные сценарии (не IPC-01 критерий и не выполнены)

При отдельном поручении модель протокола может включать оба порядка старта (RTOS-first,
Linux-first), потерянный запрос/ответ, дубликат request/delete, reorder,
произвольную задержку/timeout, заполненную очередь/буфер, и restart только
RTOS либо только Linux между request/reply/retry. Инварианты: generation
несовпадение никогда не очищает новый объект; duplicate create не создаёт
неограниченно объектов; duplicate delete не доказывает освобождение;
reply loss оставляет исход неопределённым до query/reconcile; buffer failure
не публикует частичный payload; timeout не переходит в «всё освобождено»;
только явный RTOS resource-state confirmation может менять ownership state,
и он подтверждает только перечисленные ресурсы/поколение, не общий reset.
Это не обязательные проверки плана и прогон не заявляется; модельные сигналы
нельзя смешивать с подтверждёнными сигналами оборудования.

## Итог соответствия IPC-01

* **Пара/процедура:** привязана по Linux daemon/client call и RTOS
  registration/dispatcher.
* **Сериализация:** XDR и Linux-side send-buffer assembly измерены с
  указанными границами; полный межсторонний wire serialization/receiver
  не установлен.
* **Позиции:** каждое исследованное слово/диапазон сопоставлено в таблице;
  неизвестные позиции так и обозначены. Word3 counterexample не применяется
  как доказательство несовместимости реальной пары.
* **Ownership:** исследованные Linux result/list/Delete-key позиции и RTOS
  H/table/Delete-slot позиции прослежены. Это достаточно для этих bounded
  positions; дополнительные post-reply holders и полная reclamation не
  утверждаются и не ставятся prerequisite. Ни одно сообщение не означает
  общий сброс или освобождение карты.

Следовательно, буквальный DONE не достигнут: конкретного реального
несовместимого контрпримера для пары нет, а корреляция callback-source pointer
с Linux send pointer/нижняя сериализация остаётся недоказанной. Статус
**PARTIAL** сохраняется до свидетельства, связывающего нижний byte contract;
он не заблокирован требованием доказать полную reclamation за пределами
исследованных ownership-позиций.
