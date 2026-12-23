# IPC-01: NetFifo frontend → RTOS cross-system contract

**Авторский результат: COMPLETE_PENDING для выбранной пары/ограниченного статического контракта; не DONE и не runtime-протокол.** Статически
подтверждены frontend RPC proc 1 → daemon → AmbaIPC proc 2 → RTOS
`0x10000004/v1/proc 2` → create callback. Совпадает число передаваемых
слов и их offsets для начальных 28 байт; это не доказывает равенство
полного wire layout или ownership/lifetime. Срез офлайн, runtime-доставка
не подтверждена. Основание авторского COMPLETE_PENDING: точная выбранная
пара имеет evidence обеих сторон и каждое исследованное поле отображено
либо имеет конкретный functional incompatibility counterexample; ownership
отображён до статически наблюдаемой table registration/removal boundary,
а opaque release и post-reply holder остаются явно ограниченными. Это не
заявление о полном lifetime, всех ветвях или wire/runtime protocol.

Буквальный критерий [IPC-01](../../firmware-analysis-plan.md#реестр-задач):
> Для конкретной пары RTOS/Linux RPC сообщений сопоставить процедуру, сериализацию, поля и ownership. DONE — привязанные к обеим сторонам evidence и явное сопоставление каждой исследованной позиции либо контрпример несовместимости.

Критерий допускает **альтернативу**: сопоставление каждой исследованной
позиции либо конкретный контрпример несовместимости; он не требует
полного runtime lifecycle или доказательства всех сценариев. Здесь есть
конкретный field counterexample (Linux word3 как function pointer не
вызывается RTOS: selector → fixed callback rebinding), с обеих сторон
привязанными к evidence. Остальные исследованные offsets помечены mapping,
opaque field или bounded no-read. Поэтому для выбранной пары и заявленного
среза автор считает критерий достигнутым как COMPLETE_PENDING, не
ослабляя его; runtime delivery/fully verified protocol не утверждаются.

## Контракт и порядок

1. Linux frontend использует ONC RPC program `0x50000001`, version 1,
   procedure 1. Аргумент — XDR sequence семи unsigned 32-bit слов
   (28 bytes, network byte order); ответ — одно XDR unsigned word
   (4 bytes). Длины не включают RPC framing.
2. Daemon получает decoded config, инициализирует AmbaIPC client
   `(channel=1, program=0x10000004, version=1)`. На выбранном пути сначала
   пытается proc 1 с `NULL/0` input и 88-byte output. При успехе переходит
   к proc 2; при ошибке, если client существовал до входа, также может
   перейти к proc 2, а если был создан на этом входе — возвращает result 0.
3. До proc 2 daemon записывает ровно семь слов на offsets `0..24` в
   локальный 88-byte input. RTOS proc 1 формирует отдельный 88-byte output
   O из временного T; Linux proc 2 получает `(input_len=0x58, output_len=4)`.
   При status 0 его 4-byte output становится frontend result. Эти размеры
   — аргументы API AmbaIPC, не доказанный транспортный wire framing.
4. RTOS регистрирует `(program=0x10000004, version=1)`; worker выбирает
   entry `proc−1`, шаг 8. Proc 2 выбирает `a0478820`, который принимает
   `P=r0`, читает identifier из `P+0`, selection value из `P+8`,
   проверяет `P+0xc`, подставляет callback `a0479158` при ненулевом
   `P+0xc`, иначе ноль, затем вызывает create. При успехе возвращённый
   FIFO handle записывается в ответ.

## Сопоставление полей (каждая исследованная позиция)

| Field | Linux source/write | Linux receiver/read | RTOS receiver/read | Длина / endian | Семантика и уверенность |
|---|---|---|---|---|---|
| word0, offset 0 | Frontend config word0; daemon копирует input `+0` → buffer `+0` | XDR decode proc1; daemon stores `+0` | `P+0` → identifier (`r11`) | 4 bytes; frontend XDR u32 big-endian. Нижний AmbaIPC encoding неизвестен | Совпадение offset статически доказано; это значение/value, не указатель/handle. Его прикладное значение как identifier поддержано RTOS read |
| word1, offset 4 | Config word1 → buffer `+4` | XDR decode; daemon copy; raw 88-byte application copy at `final-export.txt` `0x12840–0x12888` | `a0478854` (`04a094e5`) reads `I+4`; `a0478880` (`0ca08de5`) transfers it to `C+4`; constructor `a0450c10` reads `C+4`, and when nonzero `a0450c30` stores it at `H+0x88` | 4 bytes; Linux frontend XDR u32 is big-endian; post-decode word is raw little-endian memory copied without per-field swap on the measured library path | RTOS read and conditional downstream store established on selected normal static path; meaning/ownership not established. **Supersedes historical erroneous “reader absent” claim** (audit FAIL IPC-01, 2026-12-20). |
| word2, offset 8 | Config word2 → buffer `+8` | XDR decode; daemon copy | `P+8` → C+8, zero/nonzero selects constructor pool branch | 4 bytes | «base/virtual» не подтверждено как смысл входа. На nonzero path constructor ищет pool object по identifier C+0 и сохраняет найденный candidate pointer в H+0x10; исходное C+8 не устанавливается как base pointer |
| word3, offset 12 | Config word3 → buffer `+12` | XDR decode; daemon copy | P+0xc — selector only; nonzero selects `a0479158`, stored at C+0xc | 4 bytes | Исходное значение не становится callback pointer; callback rebinding подтверждён constructor evidence |
| word4, offset 16 | Config word4 → buffer `+16`; Linux library copies application bytes raw at `final-export.txt` `0x12878` | XDR decode; daemon copy; conditional Linux kernel/RPMsg copy preserves application offsets | `a047885c` (`108094e5`) reads `I+0x10`; `a0478888` (`18808de5`) transfers it to `C+0x10`; constructor `a0450bec` reads `C+0x10`, `a0450bf0` (`a83084e5`) stores it at `H+0xa8` | 4 bytes; XDR input network order; decoded Linux memory little-endian, raw library copy has no per-field swap; transport/delivery conditional | Reader and bounded subsequent store established, semantic name and ownership not established. **Supersedes historical erroneous “does not read” claim** (audit FAIL IPC-01, 2026-12-20). |
| word5, offset 20 | Config word5 → buffer `+20`; Linux library copies application bytes raw at `final-export.txt` `0x12878` | XDR decode; daemon copy; conditional Linux kernel/RPMsg copy preserves application offsets | `a0478860` (`147094e5`) reads `I+0x14`; `a047888c` (`1c708de5`) transfers it to `C+0x14`; constructor `a0450bf4` reads `C+0x14`, `a0450c00` (`ac3084e5`) stores it at `H+0xac` | 4 bytes; XDR input network order; decoded Linux memory little-endian, raw library copy has no per-field swap; transport/delivery conditional | Reader and bounded subsequent store established, semantic name and ownership not established. **Supersedes historical erroneous “reader unestablished” claim** (audit FAIL IPC-01, 2026-12-20). |
| word6, offset 24 | Config word6 → buffer `+24`; Linux library copies application bytes raw at `final-export.txt` `0x12878` | XDR decode; daemon copy; conditional Linux kernel/RPMsg copy preserves application offsets | `a04788d4` (`183094e5`) reads `I+0x18`; `a04788d8` tests zero; `a04788dc/88e0` form `a047908c` when nonzero; `a04788e4` (`20308de5`) writes zero or that address to `C+0x18` | 4 bytes; XDR input network order; decoded Linux memory little-endian, raw library copy has no per-field swap; transport/delivery conditional | Reader and conditional selector transformation established; semantic name and ownership not established. **Supersedes historical erroneous “reader unestablished” claim** (audit FAIL IPC-01, 2026-12-20). |
| bytes 28..87 | Linux daemon передаёт эти offsets без собственных stores после первых 28 bytes | AmbaIPC proc2 input length 88 | RTOS proc2 получает P; proc1 ранее произвёл O | 60 bytes; endian полей не задаётся видимыми RTOS transfer operations | Proc1 success O имеет explicit-store coverage 44/60 tail bytes; 16 bytes без O store в выбранном body. Не утверждать O целиком zeroed либо uninitialized |
| proc2 output, offset 0 | Output capacity 4; daemon получает его | При status 0 daemon копирует 4 bytes в frontend result | RTOS success path записывает returned FIFO handle в response | 4 bytes; byte order нижнего интерфейса не установлен; frontend XDR result u32 | Вероятная семантическая связь handle→result подтверждена только RTOS reply store + Linux copy path; wire byte order между ними не доказан |

### Адреса и свидетельства

Linux: `docs/wiki/evidence/linux-rpc-contract-ledger-20261219.md`:
proc1/XDR — `0x13360`, `0x12128`; daemon dispatch — `0x11f94`;
copy — `0x11b50–0x11b8c`; calls — `0x11b28`, `0x11bbc`; frontend
reply copy — `0x11bfc`. Первичные exports находятся в сохранённом
комплекте `linux-live-ipc-208fa709108c4792ada79db06f6bff6c`, указанные там
Linux Ghidra addresses/base относятся к этому ELF, не runtime.

RTOS: `docs/wiki/netfifo-rpc.md`: registration/table `a04793a0`,
proc-index worker `a03cb054–a03cb05c`, proc2 entry `a0478820`,
reads `a0478850`, `a0478858`, `a047889c`, callback selection
`a04788a8–a04788d0`, create `a04788e8`, handle reply
`a047891c–a0478928`. Точный RTOS image отмечен там как `2749r`,
SHA-256 `38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`,
ARM LE mapped `a0100000–a0824f67`. Это Ghidra evidence, не исполнение.

## Ownership, lifetime, unresolved contract

Linux buffer — локальный stack object; это не устанавливает lifetime RTOS
objects. Proc2 копирует выбранные значения из P в локальную C. Word0 —
identifier. Word2 P+8 становится C+8 и выбирает zero/nonzero pool branch;
label «base/virtual» не подтверждён. На nonzero path constructor ищет pool
candidate по C identifier и сохраняет найденный candidate pointer в H+0x10;
исходный C+8 не сохраняется туда как base pointer. Word3 P+0xc — selector:
callback `a0479158` либо zero хранится в **C+0xc** (stack `sp+0x14`), not
C+0x14; исходное P+0xc не сохраняется как callback pointer. Нельзя считать
Linux word3 адресом callback, который RTOS вызовет как есть. Constructor
сохраняет rebound callback в H+0xa4; это не доказывает lifetime/release.

Constructor выбирает runtime object H из pool stride `0xf8`, сохраняет H
в indexed global pointer table и по успешной ветви пишет H через caller
output pointer; proc2 затем пишет H в reply. Значит ответ на этом пути —
pool object address H, не stack C и не исходный Linux identifier. Это
измеренный retained reference/output flow, но не доказательство ownership
transfer, holder после reply или release. Не установлены lifetime candidate,
callback и FIFO и кто удерживает/освобождает handle.
Handle остаётся отдельным 32-bit result value; ownership через него не доказано.
Ни один из них нельзя трактовать
как указатель, дескриптор владения или доказательство освобождения ресурса.
Сообщение/успешный RPC reply не является подтверждением общего сброса,
освобождения карты или завершения использования ресурсов.

Неопределены: семантика word1/4/5/6; состояние 16 tail bytes без store
в выбранном O body; нижний
AmbaIPC serialization/endian/framing; связь frontend result с RTOS handle
по byte order; allocation/free и ownership/lifetime base, callback,
FIFO и handle; поведение при потере/повторе/задержке и частичном restart;
фактическая доставка и runtime state. Следовательно, буквальный IPC-01
границы ownership после opaque release и после reply остаются неизвестными;
это ограничение зафиксированного evidence, а не утверждение о полном
ownership protocol. Нельзя объявить полную совместимость.

Никакие сценарии отказа транспорта не прогонялись: без модели/исполняемой
контрактной реализации из этих статических источников невозможно доказать
поведение при потере, дубле, задержке, буферной нехватке, таймауте или
частичном перезапуске. Для реализации требуется явный bounded/owned message
contract, сериализация всех 88 bytes либо строго заданный размер, idempotency
и generation/session semantics, и отдельные подтверждения resource release;
это требования, не утверждения о текущей прошивке.

## Linux AmbaIPC byte-transfer boundary (следующий IPC-01 срез)

Исследован ровно фактический Linux binary boundary, не предполагаемый
transport. ELF identity берётся из
[Linux ELF manifest](linux-userspace-manifest-20261219.csv): daemon
`usr/bin/AmbaNetFifoDaemon`, size 12372, SHA-256
`68c71767326a783c0071beae8f1ad47e1f77efa848c5944bd33b15514cc69f40`;
импортируемая dependency `usr/lib/libambaipc.so`, size 15272, SHA-256
`582916deab395b95355ce0ab741a83d9a515670060eb12b44ef4b53b9057b004`.
Это привязка к ELF manifest, без нового hash run. Существующий Ghidra export
в `linux-live-ipc-208fa709108c4792ada79db06f6bff6c` исследовал daemon и
`libambanetfifo.so.1`, **но не libambaipc.so**. Поэтому тело реализации
`ambaipc_clnt_call`, её imports/callsites и первичные opcode evidence для неё
в имеющихся exports отсутствуют; нельзя заключить `memcpy`, byte swap или
другую трансформацию внутри неё. Новый headless import не запускался.

Измеренное ребро daemon→library call boundary, daemon Ghidra base `0x10000`,
source `daemon-config.txt:472,485` и соответствующий primary export:

| Callsite | API arguments (function-level) | Фактическое измеренное поведение |
|---|---|---|
| daemon `0x11b28` | `ambaipc_clnt_call(handle, 1, NULL, 0, &local_78, 0x58, timeout)` | 88-byte output capacity и stack pointer переданы внешней функции; её содержимое/заполнение не доказывается вызовом |
| daemon `0x11bbc` | `ambaipc_clnt_call(handle, 2, &local_78, 0x58, &local_7c, 4, timeout)` | адрес stack-buffer и literal length 88 переданы как input; адрес 4-byte stack result и literal length 4 переданы как output; status 0 ведёт к чтению `local_7c`/копированию результата |

Важно: daemon декомпиляция показывает семантические аргументы функции,
не byte-level transport frame. Первый вызов к procedure 1 вообще не
передаёт application input (`NULL,0`); второй передаёт application buffer
`0x58` и output capacity 4. Ни один факт не говорит, что ровно 88/4 байта
попадают в провод/RPMsg/socket как contiguous payload, что peer читает их
так же, либо что после API return нет async copy/lifetime. ELF-контракт
показывает dependency `libambaipc.so`; это не реализация библиотеки.

Следовательно, сопоставление endian:

* frontend ONC XDR 28-byte config и XDR 4-byte result — network order
  в Linux `libtirpc` XDR boundary;
* после daemon decode семь слов копируются обычными C `u32` assignments
  в локальные offsets 0,4,…,24. ARM Linux ELF — little-endian, поэтому
  эта операция формирует little-endian in-memory words;
* на вызове AmbaIPC pointers/lengths передаются через ABI. **Сериализация
  между этим ABI и transport boundary неизвестна.** Нельзя приравнять XDR
  network-order bytes к AmbaIPC payload bytes и нельзя объявлять raw memory
  copy по одной лишь паре pointer/length.

Измеренное ребро здесь — `daemon callsite → external
libambaipc.so:ambaipc_clnt_call` с точными lengths/pointers и ELF identity,
а не доказательство wire encoding. Чтобы закрыть именно этот gap,
## Уточнение AmbaIPC send path и ownership edge (переданные артефакты)

Переданный source: `F:\TEMP\opencode\yi-preserved-20261219\ambaipc-ipc01-20261219`,
report/final-export; импорт относится к `usr/lib/libambaipc.so`, ELF SHA-256
`582916deab395b95355ce0ab741a83d9a515670060eb12b44ef4b53b9057b004`
(тот же Linux manifest identity выше). Не запускались target и новые тесты,
ревью или hash reruns.

**Измеренное нижнее ребро:** `ambaipc_clnt_call` `0x1277` → header
`memcpy` `0x12850` → application `memcpy` `0x12878` → `nl_send_pkt`
`0x12880` → libc `send` boundary `0x12b54`, по primary instruction chain
в `F:\TEMP\opencode\yi-preserved-20261219\ambaipc-ipc01-20261219\correction.md`
и `final-export.txt`. Для `L=input_len=0x58`, обозначения из correction:
`B=*(client+0x58)`, `P=B-0x10`.

| Область | Base | Offset | Length | При L=0x58 |
|---|---|---:|---:|---|
| Internal header copy (`memcpy` `0x12850`) | B | 0 | `0x4c` | 76 bytes |
| Application input copy (`memcpy` `0x12878`) | B | `0x4c` | L | 88 bytes |
| Prefix before B | P | 0 | `0x10` | 16 bytes |
| Header relative to P | P | `0x10` | `0x4c` | 76 bytes |
| Application payload relative to P | P | `0x5c` | L | 88 bytes |
| Whole send argument | P | 0 | `L+0x5c` | `0xb4` = 180 bytes |

`0x4c` — header-copy length and application destination offset relative to
B, **not application length**. `0x5c` — payload offset relative to send
pointer P and fixed send-length addition, not total message length. Prefix
is `0x10+0x4c=0x5c`; payload is 88 bytes. The two copies show user-library
buffer assembly and raw application-byte copy on this path, without
per-field byte swap in the measured application memcpy. The source is Linux
daemon memory after frontend XDR decode, not raw XDR bytes. Header encoding
is separate; its byte order is not the payload byte order. This does not
prove kernel send semantics, peer interpretation, delivery, or end-to-end
wire bytes.

Receive path passes through libc recv and copies to caller output capacity
(4 for selected proc2); this remains user-space evidence, not proof of
kernel/peer framing. Frontend XDR result serialization is a separate layer.

**RTOS retention edge:** primary `constructor-retention.md` in
`F:\TEMP\opencode\yi-preserved-20261219\ipc01-fifo-constructor-20261219`
identifies exact image and read-only Ghidra export. In proc2, P+8 is copied
to C+8; nonzero selects a pool route, but constructor uses C+0 as identifier
to find a pool candidate and stores that found pointer in H+0x10. Thus
P+8 is not established as a base pointer. P+0xc selects callback only;
callback is stored at C+0xc (stack sp+0x14), then constructor stores it at
H+0xa4. The former C+0x14 description was wrong.

On the selected successful path H is drawn from a runtime pool with stride
0xf8, stored in the indexed global pointer table, and returned through the
output pointer to proc2; proc2 writes H to reply. This establishes that the
reply value is H, not stack C. It does not establish who owns/releases H
after reply. Candidate retention and callback stores do not prove eventual
lifetime/release.

Функциональный контрпример конкретной неверной схемы: считать Linux word3
процессным callback pointer, который RTOS вызовет как передан. Handler
проверяет лишь nonzero и заменяет значение на фиксированный callback
`a0479158`; следовательно, произвольный адрес клиента не является callback
адресом на RTOS. Это исключает эту конкретную схему, не утверждая, что
реальный Linux caller её использует, и не закрывает IPC-01 ownership.

RTOS tail уточнён по `docs/wiki/evidence/netfifo-defaultcfg-layout-20261219.md`:
на выбранном proc1 success O имеет явные stores в 44 из 60 tail bytes;
16 bytes без store в экспортированном body. Это не утверждение об их
инициализированности. Constructor `a04509dc` retention path уточнён; для
IPC-01 остаётся исследование direct handle consumers/release references.
Параллельное selected normal Delete evidence уточняет lifecycle ниже.
Авторский статус COMPLETE_PENDING относится только к буквальному IPC-01
критерию для выбранной пары, не к полному lifecycle.

## Условный normal Create → Delete transition

По `F:\TEMP\opencode\yi-preserved-20261219\ipc01-fifo-delete-20261219\create-delete-lifecycle.md`
(тот же отмеченный RTOS image SHA-256
`38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`,
read-only Ghidra export), только при предпосылках нормального успешного
Create, intact returned H, валидной памяти, active table slot и успешном
возврате opaque calls:

1. Linux delete frontend proc 2 передаёт identifier; daemon вызывает RTOS
   AmbaIPC proc 3 с 4-byte input/4-byte output (`daemon-evidence.txt`
   `0x115ac–0x115c0`, Linux Ghidra base `0x10000`). RTOS registration
   table proc 3 slot `+0x10` выбирает `a0478cb0`.
2. RTOS handler читает H из input и вызывает delete callee `a04514e4`.
   Для selected active registered object, после locks и условного вызова
   release thunk `a03bc714` при H+0xa0 nonzero (continuation требует return
   zero), normal path очищает H+0xa0, H+0x80, active H+0xc, identifier H+8,
   releases locks, затем очищает global pointer table slot
   `[a196608c+4*i]`. Callee возвращает zero; handler после этого готовит
   4-byte zero response.
3. Linux handler разделяет AmbaIPC status и 4-byte output; после успешного
   вызова копирует output к frontend result и может удалять matching local
   tracking record. Содержимое Linux helper не установлено.

Это статически измеренный условный normal transition (RTOS delete
`a0478cbc–a0478cc0`, callee `a04514e4` `a04515a0–a0451648`, handler reply
`a0478cc4–a0478ce8`; release thunk `a03bc714` target `a03c3700`). Не
утверждается общий сброс или освобождение карты. Release internals opaque;
callee не очищает в показанном участке H+0x10/base reference и H+0xa4/
callback. Поэтому post-delete release этих ссылок, callback quiescence,
reuse и окончательное memory reclamation не доказаны. Эта конкретная
граница достаточно точна для selected normal ownership transition, но не
превращает сообщение/reply в доказательство завершения всех ресурсов.
