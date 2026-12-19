# RTOS boot 2749r: переданные статические свидетельства

Источник — отчёт Ghidra MCP сессии `ses_d7224aad0ffeCw5V9iPDhu9cLF`,
переданный координатором. Ниже пересказ и фрагменты, не полный raw JSON и
не самостоятельное воспроизведение автором. Это не полный boot trace и не
наблюдение устройства.

Exact raw `38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`,
размер 7 491 432 байта, Ghidra metadata `imageBase=0`, mapped
`0xa0100000–0xa0824f67`. Независимый verifier ранее проверил хеш локального
файла: [его границы](rtos-map-initial.md#независимая-read-only-сверка-локальных-файлов);
это не аппаратный readback.

## Векторы и CPSR

Переданные первые 32 raw-байта:

```text
3d0000ea050000ea150000ea150000ea250000eafeffffead0f09fe5d0f09fe5
```

| Адрес | Статическая интерпретация |
|---|---|
| `0xa0100000` | `B 0xa01000fc` |
| `0xa0100004` | `B 0xa0100020` |
| `0xa0100008` | `B 0xa0100064`, вычислено по ARM; xref отсутствует |
| `0xa010000c` | `B 0xa0100068` |
| `0xa0100010` | `B 0xa01000ac` |
| `0xa0100014` | `B` на себя |
| `0xa0100018`, `0xa010001c` | `LDR pc,[pc,0xd0]`, литералы `0xa01000f0/f4` — `0xa03bc150/0xa03bc15c`, байты `50c13ba05cc13ba0` |

Аппаратная vector base не доказана. Default entrypoints в 0 и
`0xffff0000` вне mapped block и не подтверждают фактический вход.

По `0xa01000fc b01f10ee` — `mrc p15,0,r1,c0,c0,5`;
`0xa0100100 031001e2` — `and r1,3`;
`0xa0100104 00000fe1` — `mrs r0,cpsr`;
`0xa0100108 000051e3` — `cmp r1,0`. Используются CPSR modes
`d1,d2,d7,db,df,d3`; литералы стеков около
`0xa0100238–0xa0100294` — значения runtime RAM. Полнота MMU неизвестна.

## Secondary и primary

`0xa01001c0 cmp r1,0`, `0xa01001c4 0000000a` — `beq 0xa01001cc`,
`0xa01001c8 12f00aea` — `B 0xa03bc218`, **не BL**, несмотря на
Ghidra call xref. Secondary-функция вызывает `0xa04a43fc`, ждёт
`[0xa07895e0]==1`, вызывает `0xa04a44b8`, записывает `0x504d53`
в `0xa03c0de8` и переходит к scheduler-like `0xa03c08f4`.

Primary:

```text
a01001cc 58009fe5  ldr r0,[pc,58]  ; [a010022c] = a0fb3000
a01001d0 58109fe5  ldr r1,[pc,58]  ; [a0100230] = a1a51178
a01001d4 0310c1e3  bic r1,3
a01001d8 041081e2  add r1,4
```

Далее обнуляются `r3–r12`, записываются блоки `STMIA` по 40 байт и
слова: ограниченная интерпретация — runtime zero
`[0xa0fb3000, 0xa1a5117c)`, end exclusive. Без linker map не называть
этот диапазон всей BSS. `0xa0100228 e0ef0aea` — `B 0xa03bc1b0`,
не BL.

## Инициализация и создание задач

`0xa03bc1b8` вызывает `0xa04a1d2c`. Вызовы `0xa04975bc` по
`0xa03bc1e4` и `0xa03bc204` передают callbacks `0xa03bc168` и
`0xa03bc180`, номера `0x57` и `0x56`; ограничение регистрации
прерываний `<0x60`, это не task creation. `0xa03bc208` вызывает
`0xa03be040`; `0xa03be090` — безусловный BL к `0xa03bc260`,
хотя достижение этого места зависит от предыдущего потока и возвратов.
[Исправление по raw](rtos-boot-full-export-20261219.md).

В `0xa03bc284–0xa03bc2ac` формируются task object `0xa144d9d8`,
имя `RootTask` по `0xa060cb00`, priority `0xfe`, entry `0xa02a7968`,
stack `0xa0a8d0a0`, size из `[0xa06f30e4]`, последний аргумент 1.
`0xa03bc2b0 bl 0xa03bc2bc` доказывает статический вызов создания, не
его результат. Scheduler `0xa03c08f4` ждёт entry, исполняет WFI,
загружает SP из поля `+8` и восстанавливает контекст.

Функция root entry не определена в Ghidra; xref из `0xa02a7990` указывает
на вызов `0xa04a1dbc`. Эта функция через `0xa03bc2bc` формирует вызов
создания `App boot Manager`: entry `0xa018756c`, stack `0xa0fd7148`,
size `0x10000`, priority `0x46`. Статическая условная последовательность
не доказывает успешное создание или фактический порядок исполнения.
Контракт создания задач и полнота MMU продолжают анализироваться.

## Условная цепочка создания и фрейм

Продолжение из той же Ghidra-сессии: условная статическая цепочка
`0xa03bc260 → 0xa03bc2bc → 0xa03c4240 → 0xa03bfc90 →
0xa03c158c → 0xa03c08f4 → 0xa03c0a74 → [task+0x44]`.
Root args: `r0=0xa144d9d8`, `r1=0xa060cb00`, `r2=0xfe`,
`r3=0xa02a7968`; stack args — entry arg 0, stack `0xa0a8d0a0`,
size `[0xa06f30e4]`, autostart 1. Начальное mapped-чтение размера
`00100000` — little-endian `0x1000`, не измерение runtime RAM.

Wrapper `0xa03bc300` вызывает validator с object size `0xd8` и priority
дважды. Функция объявлена void, но машинный код сохраняет `r0` как
возврат; Root caller результат игнорирует. Переданные ветви validator:

| Код | Условие |
|---|---|
| `0xe` | null task, неверный `0xd8` или уже существующий объект |
| `3` | null entry/stack или проверки перекрытия конца |
| `5` | unsigned size `<= 0xc7`, `cmp`/`movls`/`bls` по `0xa03c437c–0xa03c4388`; [исправление](rtos-boot-full-export-20261219.md) |
| `0xf` | priority `> 0xff` |
| `0x18` | priority ниже второго порога |
| `0x10` | autostart `> 1` |
| `0x13` | проверки caller/core по `0xa03c43b4–0xa03c43dc`, `0xa03c4468–0xa03c4484` |

`0xa03c4410 B 0xa03bfc90` ведёт к normal return 0. Constructor через
`BLX 0xa04f8dec` заполняет стек `0xef` по `0xa03bfcc4` и обнуляет
объект `0xd8` по `0xa03bfce8`. По `0xa03bfd34` сохраняет entry
`r9 → task+0x44`, по `0xa03bfd38` arg `r8 → +0x48`, по
`0xa03bfd3c` aligned stack base `→ +0xc`, по `0xa03bfcfc` top `→ +0x10`.
По `0xa03bfd5c` вызывает создание frame с `r0=task`, `r1=0xa03c0a74`.

Frame `F=([task+0x10]&~7)-0x4c`:
`0xa03c158c ldr r2,[r0,0x10]`, `0xa03c1590 bic 7`,
`0xa03c1594 sub 0x4c`, `0xa03c1598 mov r3,1`,
`0xa03c159c str r3,[r2]`; `0xa03c15e4 str r1,[r2,0x40]` задаёт
начальный PC **trampoline**, не Root entry. `0xa03c1608` сохраняет
CPSR в `F+4`, `0xa03c160c` записывает `F → task+8`,
`0xa03c1614/1618` устанавливают `0x8000` в `task+0x98`.

Литералы scheduler по `0xa03c0a68`, raw
`146379a10c6379a1186879a1`, задают массивы
`0xa1796314`, `0xa179630c`, `0xa1796818`.
`0xa03c090c` загружает массив; `0xa03c0920` читает `r0=[r1]`,
`0xa03c0924` сравнивает с 0, `0xa03c0928` переходит к `0xa03c094c`
при ненуле, иначе WFI. По `0xa03c094c` читается `task+0x98`,
по `0xa03c0950` проверяется `0x8000`, по `0xa03c0958` при нуле
переход к `0xa03c08f4`; `0xa03c096c` сохраняет выбранную задачу в
массиве `0xa179630c`. `0xa03c0988` загружает SP из `task+8`,
`0xa03c099c ldmia SP!,{r4,r5}` — marker/CPSR. Ветка
`0xa03c09a4 beq 0xa03c09cc` при marker 1 не берётся;
`0xa03c09a8 msr SPSR,r5`, `0xa03c09c8 ldmia SP!,{r0-r12,lr,pc}^`
восстанавливает PC из `F+0x40` при `task+0xa0==0` и неизменённом frame.

Trampoline `0xa03c0a78 bl 0xa03c0d4c` получает текущий объект из массива
`0xa179630c` через литерал `0xa03c0d78`; `0xa03c0aa4` читает
`[r4+0x44]` в `r3`, `0xa03c0aa8` — `[r4+0x48]` в `r0`,
`0xa03c0aac blx r3`: при описанном объекте ARM Root entry вызывается
с аргументом 0. При autostart 1 constructor по `0xa03bfdd0` вызывает
`0xa03c17c4`. Выбор очереди, priority и core полностью не разобран;
выбор RootTask и её первенство не гарантированы. Runtime RAM вне mapped
block не читалась: это условное статическое доказательство, не трасса
реального выполнения.

Для продолжения переданы disassemble `0xa03bc260`, `0xa03bc2bc`,
decompile/disassemble `0xa03c4240`, disassemble `0xa03bfc90`, `0xa03c158c`,
`0xa03be040` offset 38 limit 60 (разрозненные участки scheduler),
`0xa03c0a74`, `0xa03c0d4c`; read_memory `0xa06f30e4,4`,
`0xa03c0a68,12`, `0xa03c0d78,4`.

## Независимая сверка статических байтов

По переданному отчёту verifier `ses_d72228e0bffe9MyATBEFQGdDfb` —
**PASS статических фрагментов**: `Get-FileHash` локального raw
`38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`,
Python-чтение по `address - 0xa0100000` и Ghidra disassemble. Это не
проверка автором wiki и не полный вывод инструмента.

```text
a03bfd10 741a00e3 movw r1,a74     a03bfd18 3c104ae3 movt r1,a03c
a03bfd5c 0a0600eb bl a03c158c
a03c158c 102090e5 ldr r2,[r0,10]  a03c1590 0720c2e3 bic r2,7
a03c1594 4c2042e2 sub r2,4c      a03c15e4 401082e5 str r1,[r2,40]
a03c160c 082080e5 str r2,[r0,8]
a03c0aa4 443094e5 ldr r3,[r4,44]  a03c0aa8 480094e5 ldr r0,[r4,48]
a03c0aac 33ff2fe1 blx r3
```

Также сверены `0xa0100000 3d0000ea` — `B 0xa01000fc` и
`0xa0100228 e0ef0aea` — `B 0xa03bc1b0`, не BL. PASS относится к
статическому frame и байтам, не доказывает фактическое восстановление
контекста или исполнение на устройстве.

## Переданные запросы

`get_program_info`, `list_segments`; `read_memory(0xa0100000,768)`,
`(0xa01000f0,16)`, `(0xa0100190,160)`, `(0xa010022c,104)`;
`get_xrefs_from` по `0xa0100000/04/0c/10/1c4/1c8/1cc/1d0/228`;
disassemble/decompile `0xa03bc218`, `0xa03bc1b0`, `0xa03be040`,
`0xa03bc260`, `0xa04a1dbc`; xrefs по `0xa02a7990`.
Запрос функции по `0xa01000fc` и `0xa02a7968` вернул
`FUNCTION_NOT_FOUND`: использованы raw bytes, функции не создавались.
