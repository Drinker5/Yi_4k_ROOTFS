# NetFifo: RTOS create и identifier

## Источник

Read-only Ghidra-продолжение `ses_d71f9f2b0ffehjx00555ho8Bpp`.
Exact marked 2749r, SHA-256
`38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`,
ARM LE, mapped `a0100000–a0824f67`.
Это сохранённый адресный отчёт, не полный raw JSON и не runtime-снимок.

## Различие init callback и FIFO callback

`a024552c`, если флаг `a1443d10` сброшен, передаёт `a0243d48`,
`a0243e48`, `a0244d18` в `a04793a0`. Это callbacks сервиса,
не поля FIFO object. Не следует смешивать `a0243d48` из init
с FIFO callback `a0479158` ниже.

`a04793a0` регистрирует таблицу по 8 байт на запись через `a03caab4`:
program `0x10000004`, version 1, строка `LINK_RPC_SVC_NETFIFO`.
Первая entry `a0478744`, вторая `a0478820`.

```text
a0479470 202808e3 movw r2,0x8820
a0479478 47204ae3 movt r2,0xa047
a0479494 4102a0e3 mov  r0,0x10000004
a04794a0 08208ce5 str  r2,[r12,8]
a047955c 5445fdeb bl   a03caab4
```

Позднее verifier `ses_d71f5f6cbffeuWLQhf2Yb3YbCL` отдельно проверил
RTOS worker: `a03cb054 1e3243e2` вычисляет индекс `proc−1`
modulo 32 бита, `a03cb058 833192e7` загружает entry с шагом 8,
`a03cb05c` вызывает её. Поэтому procedure 2 выбирает entry 1
`a0478820`. Также сверена установка entry на `a04794a0`.
Это выбранный статический контракт нумерации, не вся сериализация.

## RPC create → AmpFifo_Create

Последующий [ledger default configuration](evidence/netfifo-defaultcfg-layout-20261219.md)
уточняет записи proc 1 и чтения proc 2, включая ранее неизвестные первые
слова и 44 из 60 байт хвоста. Отсутствие явной записи оставшихся 16 байт
в выбранном теле не доказывает неинициализированность или уязвимость.
Сохранённый Thumb export уточняет условное обнуление временного T, но не
доказывает обнуление отдельного O; доставка и ownership не установлены.

В `a0478820` вход `P=r0`; config на `sp+8`:

```text
a0478828 mov r4,r0
a0478850 ldr r11,[r4]      ; identifier
a0478858 ldr r9,[r4,8]     ; base/virtual
a047887c str r11,[sp,8]    ; config+0
a0478884 str r9,[sp,0x10]  ; config+8
a047889c ldr r12,[r4,0xc]
a04788a8 cmp r12,0
a04788b4 movwne r3,0x9158
a04788b8 movtne r3,0xa047
a04788c0 streq r12,[sp,0x14]
a04788c4 add r0,sp,8
a04788d0 strne r3,[sp,0x14]
a04788e8 bl a04509dc
```

Следовательно config identifier — **входное слово `P+0`**,
config base/virtual — `P+8`. При `P+0xc!=0` callback `a0479158`,
иначе ноль. Проверяемый FIFO create требует ненулевой callback,
поэтому последний вариант ведёт к отказу на этой ветви.
При успехе `a047891c–a0478928` возвращённый FIFO handle
записывается в ответ. Handle не тождественен identifier.

[Срез конструктора](evidence/netfifo-constructor-retention-20261219.md):
при `C=sp+8` callback в `sp+0x14` — это **C+0x0c**, не C+0x14;
на выбранной успешной ветви он сохраняется в H+0xa4. Ненулевое C+8
выбирает поиск, а в H+0x10 записывается найденный по identifier указатель,
не исходное значение C+8. В ответе — адрес объекта H, не stack C;
время жизни и полный release-протокол этим не установлены.

[Выбранный Delete живого H](evidence/netfifo-delete-lifecycle-20261219.md)
связывает Linux frontend proc 2 с AmbaIPC proc 3 и условным RTOS
очищением перечисленных полей и записи таблицы. Нижний release,
callback quiescence, reuse, доставка и владение base не доказаны.

## Media-info может сообщить primary identifier

В подходящей live-ветви `a0243e48` список даёт `a021fbc8`:
если `[a13c82d8]` ненулевое, поле первой записи `+0x0c` получает его.

```text
a021fbd4 movw r3,0x82d8
a021fbd8 movt r3,0xa13c
a021fbe4 ldr  r3,[r3]
a021fbe8 cmp  r3,0
a021fbf8 beq  a021fc5c
a021fc00 str  r3,[r0,0xc]
a024459c ldr  r8,[r8,0xc]
a02445a8 str  r8,[r4,0x10] ; выбранный video track
```

Для выбранной primary записи stream 0 video track `+0x10`
условно равен `[a13c82d8]`. По [VideoEnc create](frame-queue.md)
это primary encoder object `a19c9ec0`, общий identifier base FIFO
и отдельного UVC virtual FIFO.

Не установлен клиентский переход `media-info track+0x10 → create P+0`.
Если он действительно передаётся и `P+8!=0`, FIFO create создаёт
отдельный virtual FIFO для base с равным identifier; конкретный запрос
и выполнение не наблюдались.

## Сопоставление с Linux

[Отдельный Linux Ghidra-срез](linux-live-ipc.md) показывает frontend
program `0x50000001/version 1`. Это **не тот же номер**, что RTOS
`0x10000004/version 1`; между ними требуется доказать daemon proxy,
а не объявлять совпадение или отсутствие связи по одним числам.
Linux-разбор выполняется в отдельном проекте, не в RTOS raw.

Позднее в Linux-проекте найден proxy: frontend proc 1 выбирает
`ipc_netfifo_create_1_svc`, тот использует AmbaIPC-client
`(1,0x10000004,1)` и proc 2. Семь входных frontend-слов копируются
в начало `0x58`-байтного input; на успешной ветви четырёхбайтный ответ
возвращается frontend. Выбор dispatcher и клиентский program/proc
независимо сверены verifier в сохранённых Linux-экспортах.
Сопоставление RTOS proc 2 с create подтверждено отдельно выше.
[Срез libambaipc](evidence/ambaipc-payload-copy-20261219.md) уточняет:
при стандартном `memcpy` выбранные 88 байт input копируются в буфер,
передаваемый libc `send` как часть 180-байтного envelope. Это не
доказательство доставки, содержимого padding или ownership.
**Полная wire-совместимость, фактический transport и доставка этим не
доказаны**, как и переход media-info track к первому слову запроса клиента.

Repro: decompile `a024552c`, `a04793a0`, `a0478820`, `a0478744`,
`a0243e48`, `a021fbc8`, `a03caab4`; disassemble `a0478820`,
`a04793a0` offset 40 limit 75, `a021fbc8`, `a0243e48`
offset 448 limit 60. Runtime RAM не читалась, база не изменялась.
