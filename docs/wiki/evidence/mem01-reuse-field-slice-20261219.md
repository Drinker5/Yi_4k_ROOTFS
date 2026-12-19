# MEM-01: field-based slice и reuse (2026-12-19)

## Статус и происхождение

**PARTIAL.** Это coordinator-preserved transcription результатов MCP,
переданных исполнителем, а не самостоятельно сохранённый tool export.
Первичных файлов dumps пока нет: это ограничение воспроизводимости.
Повторный анализ при сохранении не проводился. Аппаратный STOP сохраняется;
авторский счёт 14/20, подтверждённый 9/20.

По сообщению исполнителя, SHA-256 исходного marked RTOS независимо
пересчитан `Get-FileHash` и совпал с MCP metadata:
`38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`.
Runtime mapping `a0100000..a0824f67`, file offset = VA − `a0100000`;
metadata imageBase `0` учитывается отдельно.

Метод — новый **FIELD-BASED scan**, не xref-only. Из прежних exports
предполагается context `a19c7a00+index*80`: `+50/+54` ring size/base,
`+40/+44` produced, `+48/+4c` consumed, `+5c/+60` metadata cursors.
Это прежние предположительные обозначения, не новые доказанные имена.

## Новый MCP body: FUN_a04612bc

`FUN_a04612bc`, `a04612bc..a046135b`, file offset `3612bc`.
Ниже — переданные выбранные строки, **не полный body dump**:

```text
a04612bc 011051e2 subs r1,r1,#1
a04612c4 0110a013 movne r1,#1
a04612c8 004a07e3 movw r4,#7a00
a04612cc 8163a0e1 mov r6,r1,lsl#7
a04612d0 9c414ae3 movt r4,#a19c
a04612e4 064084e0 add r4,r4,r6
a04612f0 5d6cfdeb bl a03bc46c
a04612f4 bc13d4e1 ldrh r1,[r4,#3c]
a04612f8 010051e3 cmp r1,#1
a04612fc 0d00001a bne a0461338
a0461300 483094e5 ldr r3,[r4,#48]
a0461304 0060a0e3 mov r6,#0
a0461308 401094e5 ldr r1,[r4,#40]
a046130c 011063e0 rsb r1,r3,r1
a0461310 001088e5 str r1,[r8,#0]
a0461314 583094e5 ldr r3,[r4,#58]
a0461318 030051e1 cmp r1,r3
a046131c 0010a093 movls r1,#0
a0461320 0110a083 movhi r1,#1
a0461324 001087e5 str r1,[r7,#0]
a0461328 0500a0e1 cpy r0,r5
a046132c 596cfdeb bl a03bc498
a0461330 0600a0e1 cpy r0,r6
a0461334 f081bde8 ldmia sp!,{r4,r5,r6,r7,r8,pc}
a0461338 0030e0e3 mvn r3,#0
a046133c 0120a0e3 mov r2,#1
a0461344 003088e5 str r3,[r8,#0]
a046134c 002087e5 str r2,[r7,#0]
a0461350 0360a0e1 cpy r6,r3
a0461354 6417f9eb bl a02a70ec
a0461358 f2ffffea b a0461328
```

По заявлению исполнителя о полном просмотренном body, продвижения
producer/payload нет, чтения `+4c` нет, вычитание 32-битное. При guard
`short [context+3c]==1` outputs — `produced.low-consumed.low` и boolean
unsigned `diff > [context+58]`; иначе outputs `-1` и `1`, а также error.
Исключена только эта функция как самостоятельный reuse guard;
продолжение по callers приведено ниже.

Переданный точный результат MCP `get_function_calls`:

```json
{"function":{"name":"FUN_a04612bc","address":"a04612bc"},"callers":{"items":[{"call_site":"a0471294","caller":{"name":"FUN_a0471270","address":"a0471270"},"ref_type":"UNCONDITIONAL_CALL","direct":true},{"call_site":"a0466c5c","caller":{"name":"FUN_a0466c38","address":"a0466c38"},"ref_type":"UNCONDITIONAL_CALL","direct":true}],"offset":0,"limit":100,"total":2,"has_more":false},"callees":null}
```

## Другие исключённые bounded кандидаты

* `a0460e58..a0460ec3`, offset `360e58`: init с двумя mutex.
  Выбранные инструкции: `a0460e64 ldr r3,[r4,#0]`;
  `a0460e68 cmp r3,#1`; `a0460e94 str r3,[r4,#0]`.
  По сообщению исполнителя, движения consumed/payload нет.
* `a0461240..a04612bb`, offset `361240`: callback deregister.
  Выбранные инструкции: `a0461260 ldr r3,[r12,lr,lsl#2]`;
  `a0461264 cmp r3,r2`; `a046127c str r4,[r12,lr,lsl#2]`.
  При `param1<=2` адресуются slots `base+(param1+42)*4`;
  сравнивается указатель.

## Raw scan и его пределы

Inline Python scan исполнителя только читал A32 aligned words.
Точные literals `a19c7a00`, `a19c7a48`, `a19c7a4c`, `a19c7a80`,
`a19c7ac8`, `a19c7acc` не найдены.

Пары `MOVW #7a00` / `MOVT #a19c` в один регистр с расстоянием
до 8 инструкций:

| MOVW | MOVT | Регистр |
|---|---|---|
| `a0460758` | `a0460760` | r6 |
| `a046084c` | `a0460850` | r2 |
| `a046087c` | `a0460880` | r11 |
| `a04609ac` | `a04609b4` | r1 |
| `a04609e0` | `a04609e8` | r1 |
| `a0460a14` | `a0460a18` | r1 |
| `a0460e5c` | `a0460e60` | r4 |
| `a0460f28` | `a0460f30` | r7 |
| `a04610c4` | `a04610cc` | r4 |
| `a0461148` | `a0461150` | r3 |
| `a0461188` | `a0461190` | r3 |
| `a04611dc` | `a04611e4` | r12 |
| `a0461250` | `a0461258` | r12 |
| `a04612c8` | `a04612d0` | r4 |

Scan не охватывает Thumb, unaligned words, другие константы и более
длинные последовательности. Общий поиск не объявляется исчерпанным.

## Продолжение: оба прямых caller

Ниже — coordinator-preserved transcription переданного результата Ghidra
MCP, не raw export. По сообщению исполнителя оба прямых caller разобраны
полностью; MEM-01 остаётся **PARTIAL**.

### Diff wrapper и его caller

`a0471270..a04712a3`, offset `371270`; переданный decompile:

```c
undefined4 FUN_a0471270(void) {
    undefined4 local_10;
    undefined4 local_c[2];
    local_10 = 0;
    local_c[0] = 0;
    FUN_a04612bc(0, 1, &local_10, local_c);
    return local_10;
}
```

Ключевые инструкции: `a047127c mov r1,#1`;
`a0471280 cpy r0,r12` (`r12=0`); `a0471284 cpy r2,sp`;
`a0471288 add r3,sp,#4`; `a0471294 bl a04612bc`;
`a0471298 ldr r0,[sp,#0]`; `a04712a0 ldr pc,[sp],#4`.
Wrapper игнорирует bool и return вызываемой функции, возвращая diff.

Единственный indexed direct caller — `a0221a0c`, call site `a0221a10`.
Переданный полный body `a0221a0c..a0221a1f`, offset `121a0c`:

```text
a0221a0c 08402de9 stmdb sp!,{r3,lr}
a0221a10 163e09eb bl a0471270
a0221a14 010070e3 cmn r0,#1
a0221a18 0000a003 moveq r0,#0
a0221a1c 0880bde8 ldmia sp!,{r3,pc}
```

При `diff==-1` возвращается 0, иначе diff передаётся выше;
reporting sink не доказан.

### Threshold wrapper и неопределённый enclosing CFG

`a0466c38..a0466c77`, offset `366c38`; переданный decompile:

```c
int FUN_a0466c38(void) {
    undefined4 local_10;
    int local_c[2];
    local_10 = 0;
    local_c[0] = 0;
    FUN_a04612bc(2, 3, &local_10, local_c);
    return -(uint)(local_c[0] != 0);
}
```

Ключевые инструкции: `a0466c44 mov r1,#3`;
`a0466c50 mov r0,#2`; `a0466c5c bl a04612bc`;
`a0466c60 ldr r0,[sp,#4]`; `a0466c64 adds r0,r0,#0`;
`a0466c68 movne r0,#1`; `a0466c6c rsb r0,r0,#0`;
`a0466c74 ldr pc,[sp],#4`. Wrapper игнорирует diff и return
вызываемой функции.

MCP direct call sites: `a0468f04`, `a046909c`, `a04698ec`,
`a0469a10`; у всех `caller:null`. Для выбранного `a0468f04`
`get_function_by_address` вернул `[FUNCTION_NOT_FOUND] No function
found at or containing a0468f04`. Переданные 32 байта memory:

```text
4bf7ffeb010070e36400a0e3faffff0a14c09de50500a0e3b620dbe1b830dbe1
```

На этом MCP-срезе без enclosing CFG это не классифицировалось как admission
или reporting. Отсутствие function definition — технический недостаток MCP,
не opaque DSP boundary.

## Продолжение isolated headless

[Пакет threshold caller](mem01-threshold-caller-20261219.md) восстановил
выбранный switch body и показывает: `a0466c38()==-1` ведёт к wait/retry,
выход — к копированию трёхсловного descriptor в ring. Это порядок
threshold перед enqueue, не доказательство DSP payload retention или
полного поведения диспетчера. Следующий различающий шаг — provenance и
consumption трёх слов. MEM-01 остаётся PARTIAL.
