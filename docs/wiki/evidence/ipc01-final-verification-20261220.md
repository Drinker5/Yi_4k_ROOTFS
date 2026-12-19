# IPC-01: итоговый аудит выбранной пары, 2026-12-20

## Перепроверка четырёх исправлений, 2026-12-20

**Итоговый вердикт по выбранному критерию: PASS.** После первого аудита
автор исправил четыре строки таблицы полей в межсистемном ledger и две
связанные строки receiver ledger. Ручная сверка исправлений с сохранённым
`constructor-export.txt` и отдельная проверка приведённых ниже raw bytes
дали четыре PASS. Первоначальный FAIL и его машинные результаты сохранены
ниже как история, а не переименованы в ошибку скрипта.

| Исправленная позиция | Подтверждённое чтение и ограниченный дальнейший переход | Вердикт |
|---|---|---|
| `+0x04` | `a0478854 04a094e5 → a0478880 0ca08de5`: `I+4→C+4`; `a0450c10 042097e5` читает `C+4`, сравнение/ветвь `a0450c14–0c18` при ненуле ведут к store `a0450c30 882084e5` в `H+0x88`. При нуле этот прямой перенос значения не заявляется. | PASS |
| `+0x10` | `a047885c 108094e5 → a0478888 18808de5`: `I+0x10→C+0x10`; `a0450bec 103097e5 → a0450bf0 a83084e5`: `C+0x10→H+0xa8` на выбранном constructor path. | PASS |
| `+0x14` | `a0478860 147094e5 → a047888c 1c708de5`: `I+0x14→C+0x14`; `a0450bf4 143097e5 → a0450c00 ac3084e5`: `C+0x14→H+0xac` на выбранном path. | PASS |
| `+0x18` | `a04788d4 183094e5` читает word; `a04788d8 000053e3` сравнивает с нулём; `a04788dc 8c300913` и `a04788e0 47304a13` при ненуле формируют `a047908c`; `a04788e4 20308de5` пишет ноль либо этот адрес в `C+0x18`. Исходный word не объявляется сохранённым pointer. | PASS |

Ручная проверка включает условия и направление переносов; отдельный
скрипт проверил только соответствующие слова исправленных строк,
сохранённого экспорта и exact raw, не повторяя прежние 2093 проверки.
Файлы `correctionreview.py`, `correctionreview-results.json`,
`correctionreview.log`, `correctionreview-exit.txt` сохранены рядом с
артефактами исходного аудита; exit **0**. Для остальных рёбер, позиций,
идентичностей и ограниченного ownership используется сохранённый ниже
первый полный аудит, не новый прогон.

Локальные ссылки отчёта и изменённых строк двух авторских документов
проверены Markdown-парсером `markdown-it`: шесть ссылок, ошибок 0.
Это целевая проверка, не повтор DOC-01; журнал и результат имеют префикс
`correctionreview-links`.

Эти четыре исправления устранили единственные основания прежнего FAIL.
Исследованные ownership-позиции остаются покрытыми в прежних рёбрах 8–11:
Linux result/list/Delete и RTOS H/table/условное очищение slot. Смысл
четырёх слов и ownership возможных ссылаемых ими объектов не установлены
и не подменяются догадками; полная reclamation и все holders вне выбранного
критерия. Отклонённая гипотеза word3 не используется как основание PASS.
Связанные исторические PARTIAL и старые формулировки в других разделах
не являются новой проверкой или утверждением несовместимости.

## Исторический первый аудит — FAIL до исправлений

**Первоначальный вердикт: FAIL для тогдашнего опубликованного сопоставления IPC-01.** Находка
ограничена четырьмя позициями: таблица
[межсистемного ledger](netfifo-cross-system-contract-20261219.md#сопоставление-полей-каждая-исследованная-позиция)
утверждает, что RTOS не читает или не имеет установленного reader для
слов `+0x04`, `+0x10`, `+0x14`, `+0x18`. Сохранённый первичный экспорт
`constructor-export.txt:1293–1343` показывает обратное. Ниже дано
исправленное наблюдение по каждому слову. Это **не** доказательство
несовместимости реальной пары: прежняя гипотеза о word3 как переданном
callback pointer также не используется как контрпример.

Данные и ручные вердикты относятся к выбранному статическому normal path;
доставка, выполнение и полное освобождение объектов не заявляются.

## Идентичность и метод

Повторно проверены SHA-256 исходных файлов:

| Обозначение | Источник | SHA-256 / карта |
|---|---|---|
| R | marked RTOS `yi-localbusy-v2-2749r-marked.a9s` | `38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`; VA `a0100000..a0824f67`, offset = VA − `a0100000` |
| K | stock `base-parts/_part_lnx.a9s` | `d2a56ebe33f42866466b37b4a8ac29cf79a5c60c035ea776c431567ddeec1f7f`; VA `40008000..40586f2f`, offset = VA − `40008000` |
| D | `base-tree/usr/bin/AmbaNetFifoDaemon` | `68c71767326a783c0071beae8f1ad47e1f77efa848c5944bd33b15514cc69f40`; Ghidra base `0x10000` |
| A | `base-tree/usr/lib/libambaipc.so` | `582916deab395b95355ce0ab741a83d9a515670060eb12b44ef4b53b9057b004`; Ghidra base `0x10000` |
| L | `base-tree/usr/lib/libambanetfifo.so.1` | `5bf43e501be9bddea62b89724c2fa74fd5251f6a4097f8a279a139f1d37ae090`; Ghidra base `0x10000` |

Для R и K metadata imageBase 0 не подменяет указанные базы блоков.
ELF offsets D/A/L вычислены из host `readelf -lW` и Ghidra mapping,
не из runtime-адресов. Идентичности сверены с
[ELF manifest](linux-userspace-manifest-20261219.csv) и
[payload manifest](firmware-payload-manifest-20261219.csv).

Семантические вердикты таблиц — **ручная** сверка существующих exports.
Автоматическая сверка исходных байтов описана в конце; совпадение байтов
само по себе не подтверждает интерпретацию.

## Конечные рёбра

| № | Ребро и существенное условие | Primary instructions | Вердикт |
|---|---|---|---|
| 1 | Linux ONC Create proc 1: XDR семь u32/28 байт; daemon копирует семь декодированных слов в 88-байтный буфер, затем условно вызывает AmbaIPC proc 2. При ошибке proc 1 продолжение возможно только на ветви ранее существовавшего client. | L `0x13360–0x134fc`; D `0x11abc–0x11bbc`, `linux-live-ipc-208fa709108c4792ada79db06f6bff6c/{library-final,daemon-config}.txt` | PASS |
| 2 | Daemon client `(1,0x10000004,1)`; proc 2 input `0x58`, output capacity 4. A копирует header `0x4c` и application в `B+0x4c`, отправляет `P=B−0x10`, длину `0xb4`. | D `0x11620–0x11628`, `0x11b94–0x11bbc`; A `0x1279c–0x127a0`, `0x12840–0x12888`, `0x12b2c–0x12b54`, `ambaipc-ipc01-20261219/final-export.txt` | PASS |
| 3 | Kernel netlink protocol 25: при успешных alloc/copy/lookup `sendmsg` копирует пользовательские байты в skb и направляет на зарегистрированный callback; `Q=skb.data`, `S=Q+0x10`, `N=u32[Q]−0x10`. | K `0x4052cf14–0x4052cf58`, `0x40329640`, `0x4032a014`, `0x40329dbc`, `0x4001f004–0x4001f010`; `ipc01-receiver-20261219/kernel-{init,netlink,router}.txt` | PASS |
| 4 | Router по service type, host и ненулевому port выбирает зарегистрированный RPMsg transport. Kernel пишет timer в `S+0x38`, строит **новый** 16-byte header и копирует `N=0xa4` байта из S в `X+0x10`. Условны валидные port/slot/rpdev и успешные buffer/queue операции. | K `0x4001f044–0x4001f07c`, `0x4001f2a0–0x4001f2ec`, `0x402f3ad8–0x402f3b4c`; `kernel-router.txt`, `kernel-init.txt` | PASS |
| 5 | При совпадении endpoint RTOS queue передаёт `X+0x10` и `u16le[X+0xc]`; callback вычисляет `L=N−0x4c`, port dispatcher вызывает service. `N>=0x4c` — предпосылка, не приписанная проверка. | R `a03c92e4–a03c9370`, `a03c9210`, `a03c84f4–a03c8504`, `a03c83d4–a03c84e4`; `receiver-{queue,payload,transport,edges}.txt` | PASS |
| 6 | Service сохраняет S/L, ставит работу; worker копирует `L+0x4c`, выбирает `proc−1`, stride 8. При регистрации program `0x10000004`, v1, proc 2 выбирается `a0478820`, input соответствует `X+0x5c`. | R `a03ca870`, `a03cae44–a03cae58`, `a03cb050–a03cb05c`, `a04793a0–a047955c`; `rtos-threadpool-worker.txt`, `netfifo-export.txt` | PASS |
| 7 | Сопоставление всех полей 88-byte input. Четыре утверждения опубликованной таблицы об отсутствии reader противоречат инструкциям; исправленные позиции — ниже. | D `0x11b50–0x11b8c`; R `a0478820–a0478934`, `ipc01-fifo-constructor-20261219/constructor-export.txt` | **FAIL** |
| 8 | На успешном условном пути constructor выбирает H из pool, сохраняет его в indexed table и output; proc 2 записывает H в reply. Candidate/callback retention ограничены показанными stores, не полным lifetime. | R `a04509dc–a0450d24`, `a045104c–a0451088`, `a04788e8–a0478928`; `constructor-export.txt` | PASS |
| 9 | Normal reply: RTOS reply service → Linux RPMsg/netlink → bounded library receive → daemon result при status 0 → внешний XDR u32. Все переходы условны на matching ports и успех вызовов. | R `a03c86d8`, `receiver-transport.txt`; K `kernel-reply.txt`, включая `4001ee70–4001eea4`; A `final-export.txt` `0x1288c` далее; D `daemon-config.txt` `0x11bbc–0x11c00` | PASS |
| 10 | Linux при успешных QuerySD/malloc сохраняет H в word0 локальной записи. Delete сериализует свой аргумент, daemon вызывает proc 3 и ищет совпадающий word0. Конкретный внешний caller Create→Delete и внутренность list helper не доказаны. | D `0x11bfc–0x11c68`, `0x11ca4–0x11d48`, `0x11598–0x115c0`; L `0x12348–0x12398`; `daemon-config.txt`, `daemon-evidence.txt`, `library-evidence.txt` | PASS |
| 11 | При живом H, active slot, locks и успешных opaque returns RTOS Delete очищает H `+0xa0,+0x80,+0xc,+8`, затем table slot и формирует zero reply. Не утверждается release H `+0x10/+0xa4` или полная reclamation. | R `a0478cb0–a0478ce8`, `a04514e4–a0451648`; `ipc01-fifo-delete-20261219/delete-export.txt` | PASS |

## Каждая исследованная позиция

`P` — Linux netlink send buffer, `S=P+0x10` до копирования и
`S=X+0x10` в доставленном RPMsg frame, `I=X+0x5c` — вход proc 2;
разные буферы не объявляются одним объектом. `C=sp+8` — локальная
конфигурация RTOS proc 2, `H` — выбранный объект constructor. Таблица
условна на normal path и корректную доставку.

| Позиция | Linux → RTOS / ограничение | Вердикт опубликованного сопоставления |
|---|---|---|
| Frontend request | ONC proc 1: семь XDR u32, network order; после decode daemon пишет слова в локальный буфер; RTOS AmbaIPC proc 2 — другой интерфейс. | PASS |
| `P+0..0xf` | Netlink header; kernel строит **новый** RPMsg header X с endpoint IDs и LE16 длиной `0xa4`, не копируя этот header как RPMsg header. | PASS |
| Service `S+0..0x4b` | 76 байт копируются в RPMsg payload; kernel отдельно записывает timer в `S+0x38`. Receiver позднее может менять служебные поля. | PASS |
| Service timer `S+0x38` | `P/X+0x48` относительно соответствующего frame; вне application. Численный смысл timer не утверждается. | PASS |
| Application `I+0..0x57` | 88 байт raw memory после XDR decode; условная копия через библиотеку/kernel и RTOS worker. Это не XDR bytes и не наблюдение доставки. | PASS |
| word0 `+0` | R `a0478850→a047887c`: `I+0→C+0`; `a0450bc4–0bc8`: identifier `C+0→H+8`. | PASS |
| word1 `+4` | R `a0478854 04a094e5`, offset `0x378854`, **читает** `I+4`; `a0478880 0ca08de5` пишет `C+4`. Constructor `a0450c10 042097e5` читает `C+4`; при ненуле `a0450c30 882084e5` пишет значение в `H+0x88`. | **FAIL:** заявлено отсутствие reader |
| word2 `+8` | `a0478858→a0478884`: `I+8→C+8`, zero/nonzero selector. На выбранной ненулевой ветви constructor ищет candidate по identifier и сохраняет найденный pointer в `H+0x10`, не исходный word2. | PASS |
| word3 `+0xc` | `a047889c–88d0`: значение — selector; `C+0xc` получает 0 либо фиксированный `a0479158`, затем `H+0xa4`. Linux также использует decoded `config[3]` в QuerySD. Предположение, что Linux посылает callback pointer, не доказано. | PASS |
| word4 `+0x10` | `a047885c 108094e5` читает `I+0x10`; `a0478888 18808de5` пишет `C+0x10`; `a0450bec 103097e5` и `a0450bf0 a83084e5` переносят его в `H+0xa8`. | **FAIL:** заявлено «не читает» |
| word5 `+0x14` | `a0478860 147094e5` читает `I+0x14`; `a047888c 1c708de5` пишет `C+0x14`; `a0450bf4 143097e5` и `a0450c00 ac3084e5` переносят его в `H+0xac`. | **FAIL:** заявлен неустановленный reader |
| word6 `+0x18` | `a04788d4 183094e5` читает `I+0x18`, `a04788d8` сравнивает с 0; `a04788dc/88e0` при ненуле формируют `a047908c`, `a04788e4 20308de5` пишет 0 либо этот адрес в `C+0x18`. | **FAIL:** заявлен неустановленный reader |
| Tail `+0x1c` | Proc 1 явно пишет 1 байт в O; proc 2 читает в `C+0x1c`; constructor переносит byte в `H+0xb0`. | PASS |
| Tail `+0x1d..0x1f` | Нет store в O или read I в выбранных телах; значение неизвестно, не объявляется неинициализированным. | PASS |
| Tail `+0x20`, `+0x24` | Два отдельных 4-byte O store / I read → те же offsets C; constructor пишет `H+0xb8/+0xbc`. | PASS |
| Tail `+0x28..0x2f` | Восемь байт O store / I read → те же offsets C; `C+0x28→H+0xc8` в общем участке constructor. | PASS |
| Tail `+0x30`, `+0x31` | Два byte store/read → соответствующие C offsets; смысл не установлен. | PASS |
| Tail `+0x32..0x37` | Нет O store / I read в выбранных телах; значение неизвестно. | PASS |
| Tail `+0x38..0x3f` | Восемь байт store/read → соответствующий участок C. | PASS |
| Tail `+0x40` | Byte store/read → `C+0x40`. | PASS |
| Tail `+0x41..0x47` | Нет O store / I read в выбранных телах; значение неизвестно. | PASS |
| Tail `+0x48..0x4f` | Восемь байт store/read → C; **не** service timer `S+0x38`. | PASS |
| Tail `+0x50..0x57` | Восемь байт store/read → C. | PASS |
| Reply H, 4 байта | RTOS успешный constructor → output pointer → reply; Linux при status 0 копирует output в frontend result, при дополнительных условиях — в tracking record. | PASS |
| H / table / Delete | RTOS table удерживает H; показанный normal Delete условно очищает перечисленные поля и slot. Linux Delete key сопоставляется с word0 локальной записи; полная reclamation и все holders вне среза. | PASS в ограниченном scope |

Для tail `+0x1c..0x57` опубликованное подробное evidence
[defaultcfg-layout](netfifo-defaultcfg-layout-20261219.md#tail-byte-ledger-explicit-successful-proc1-stores-and-proc2-reads)
показывает 44 байта явных O stores и 16 без store в выбранном теле. Proc 1
success и использование его output не предполагаются на ошибочной ветви.
Адреса всех перечисленных инструкций и точные raw bytes сохранены в
`instructions.csv`; для R file offset равен указанному VA минус `a0100000`.

## Воспроизводимые результаты

В `F:\TEMP\opencode\yi-preserved-20261219\ipc01-final-verification-20261220\`
сохранены `verify.py`, `commands.txt`, `positions.json` (25 позиций),
`edges.json` (11 рёбер), `instructions.csv`, `sources.json`, `checks.json`,
`readelf-{D,A,L}.txt`, `run.log`, `exit-code.txt` и `result.json`.
Скрипт проверил source hashes и **2093** instruction instances с явно
указанными в exports байтами: несовпадений 0. Для ещё **379** строк
Linux-экспорты не содержат байтовой колонки; raw bytes и offsets сняты с
файла, но сравнение с отсутствующей колонкой не заявляется. Экземпляры
могут перекрываться. Автоматический exit **0** означает успех этих
проверок; ручной итог критерия — **FAIL**, четыре полевых утверждения
опровергнуты выше.

Не проводились runtime-доставка, target execution, эмуляция, исследование
DSP payload retention, всех holders, полного release или восстановление
недостающих CFG. Ошибочные четыре reader-утверждения требуют исправления
авторского contract ledger; план и другие документы здесь не изменялись.
