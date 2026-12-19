# App_boot_Manager: переданный Ghidra-разбор

Источник — отчёт Ghidra MCP сессии `ses_d7224aad0ffeCw5V9iPDhu9cLF`,
переданный координатором. Это расшифровка отдельных результатов, не полный
raw JSON и не независимое воспроизведение автором wiki. Рассматривается
exact marked RTOS `38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`;
границы идентичности локального файла — в
[boot evidence](boot-startup-20261219.md). Камера не исследовалась.

## Исправление ребра создания

Прежний отчёт ошибочно сообщил отсутствующее ребро к entry. Разнесённое
тело `FUN_a04a1dbc` включает `0xa0187df4–0xa0187e90`:
`0xa04a1e20 B 0xa0187e84`; `0xa0187e88 BL 0xa0296994`;
`0xa0187e90 B 0xa0187df4`; по `0xa0187e38` — `BL 0xa03bc2bc`.
Это исправление статической привязки, не неопределённость о наличии ребра.

Переданные инструкции подготовки:

```text
a0187df4 movw r0,7148      a0187dfc mov r12,10000
a0187e08 movt r0,a0fd      a0187e10 movw r1,c058
a0187e14 movw r3,756c      a0187e18 str r0,[sp,4]
a0187e1c str r2,[sp,c]     a0187e20 add r0,r0,r12
a0187e24 mov r2,46         a0187e28 str lr,[sp]
a0187e2c str r12,[sp,8]    a0187e30 movt r1,a055
a0187e34 movt r3,a018      a0187e38 bl a03bc2bc
```

Числа шестнадцатеричные; к `0xa0187e1c` `r2=1`, к записи `[sp]`
`lr=0`. Task object `0xa0fe7148`, имя по `0xa055c058` —
`App_boot_Manager`, entry `0xa018756c`, entry arg 0, stack `0xa0fd7148`,
size `0x10000`, priority `0x46`, autostart 1.
`0xa0187e3c–0xa0187e40` проверяют ненулевую ошибку и ведут к журналу,
но оба пути достигают `0xa0187e64 bl 0xa03bc7d8(task,1)`. Нулевой возврат
внешней функции не гарантирует успешного создания.

## Ограниченная карта entry

`FUN_a018756c` охватывает `0xa018756c–0xa0187de7`; инструмент сообщил
113 распознанных прямых вызовов. Ниже только переданные ключевые места,
не полный список и не закрытие семантики всех 113:

| Site | Переданный статический результат и предел |
|---|---|
| `0xa0187650/766c` | Вызовы `0xa03bc6b0`. |
| `0xa0187678–768c` | В порядке следуют `0xa02a80f4`, `0xa0482668`, `0xa0296674`, `0xa0481cf4`, `0xa0481cf8`, `0xa0488ec0`; роли не установлены. |
| `0xa0187778` | `0xa02a6e3c` формирует `AmbaPrintTask`, имя `0xa05b14e8`, entry `0xa02a6660`, create `0xa02a6f68`, autostart 0 по `0xa02a6f60`; результат проверяется `0xa02a6f6c–70`, caller `0xa018777c` игнорирует. |
| `0xa0187830–7840` | Вызовы `0xa04891fc`, `0xa04822c8`, `0xa029e06c`, `0xa032dfe0`, `0xa029bcec`. |
| `0xa0187a2c` | `0xa029a7d8`, затем `cmp 0` / `bne 0xa0187db0`. |
| `0xa0187a74` | `0xa045037c` (`AmpFifo_Init`), затем `cmp 0` / `bne 0xa0187d3c`. |
| `0xa0187a80` | DCF helper `0xa0187310`: `0xa01e760c`, неотрицательный результат ведёт к строке `DCF_init_ok` `0xa055b998`, xref `0xa01873d0`. Вызов и строка не доказывают runtime PASS. |
| `0xa0187a98/7a9c/7aa0` | `0xa02968f4`, `0xa0204818`, `0xa029b1f8`; пары `libfs.a` / `libaudio.a` к `0xa029b194`, таблица шага `0x1c` и условный вызов function pointer. Это не доказательство регистрации API или семантики всех библиотек; [UVC — metadata](libraries-20261219.md#уточнение-семантики-uvc--build-metadata). |
| `0xa0187bc4/7bdc/7be0` | `0xa01e6258`, `0xa01e5ce8`, `0xa01e627c`. Последняя создаёт `AppLib_Host_Control_Manager`, имя `0xa057e628`, entry `0xa01e5bd4` по `0xa01e638c`, priority `0x6e`, stack `0x10000`, autostart 1. Результат проверяется `0xa01e6390–94`, при нуле вызывается `0xa03bc7d8`. |

Достижимость USB и Linux link ограниченной картой не установлена.
Указанные вызовы и проверки — статические, не доказательство выполнения,
создания задач или успешной инициализации в runtime.

## Независимая точечная сверка

По переданному результату `yi-arm-analysis` независимо запросил страницы
`get_function_calls`: 30 + 30 + 30 + 23, всего 113 уникальных вызовов,
отсортированные множества совпали. Переданный каталог сохранён ниже.
Независимая точечная проверка Ghidra также показала
`0xa0187e14 movw r3,0x756c`, `0xa0187e34 movt r3,0xa018`,
`0xa0187e38 bl 0xa03bc2bc`; wrapper по `0xa03bc2e0` переносит `r3 → r2`,
по `0xa03bc300` вызывает `0xa03c4240`. По `0xa055c058` прочитано
NUL-terminated имя `App_boot_Manager`. Это сверка статических данных,
не результат фактического создания задачи. Результат передан исполнителем,
не воспроизведён автором wiki.

## Переданный каталог прямых вызовов

Переданный экспорт `get_function_calls` из сессии
`ses_d721d0624ffeRU8Obtha2ejIBH`; каждый ряд — `UNCONDITIONAL_CALL`,
`direct=true`. Запись воспроизводит переданные пары, не является полным
raw JSON или самостоятельной проверкой Ghidra автором wiki. Статический
вызов не подтверждает исполнение или семантику цели.

```csv
callsite,target,type,direct
a0187650,a03bc6b0,UNCONDITIONAL_CALL,true
a018766c,a03bc6b0,UNCONDITIONAL_CALL,true
a0187678,a02a80f4,UNCONDITIONAL_CALL,true
a018767c,a0482668,UNCONDITIONAL_CALL,true
a0187680,a0296674,UNCONDITIONAL_CALL,true
a0187684,a0481cf4,UNCONDITIONAL_CALL,true
a0187688,a0481cf8,UNCONDITIONAL_CALL,true
a018768c,a0488ec0,UNCONDITIONAL_CALL,true
a0187698,a01e66f4,UNCONDITIONAL_CALL,true
a01876b0,a01e6714,UNCONDITIONAL_CALL,true
a01876b4,a0187414,UNCONDITIONAL_CALL,true
a01876bc,a0186500,UNCONDITIONAL_CALL,true
a01876e8,a0296030,UNCONDITIONAL_CALL,true
a0187720,a048e7bc,UNCONDITIONAL_CALL,true
a0187748,a048e7bc,UNCONDITIONAL_CALL,true
a0187778,a02a6e3c,UNCONDITIONAL_CALL,true
a0187780,a02a702c,UNCONDITIONAL_CALL,true
a018778c,a02a6fb0,UNCONDITIONAL_CALL,true
a0187798,a02a70ec,UNCONDITIONAL_CALL,true
a01877b8,a02a70ec,UNCONDITIONAL_CALL,true
a01877d8,a02a70ec,UNCONDITIONAL_CALL,true
a01877f8,a02a70ec,UNCONDITIONAL_CALL,true
a0187820,a02a70ec,UNCONDITIONAL_CALL,true
a018782c,a02a70ec,UNCONDITIONAL_CALL,true
a0187830,a04891fc,UNCONDITIONAL_CALL,true
a0187834,a04822c8,UNCONDITIONAL_CALL,true
a0187838,a029e06c,UNCONDITIONAL_CALL,true
a018783c,a032dfe0,UNCONDITIONAL_CALL,true
a0187840,a029bcec,UNCONDITIONAL_CALL,true
a0187868,a02a70ec,UNCONDITIONAL_CALL,true
a018786c,a0483140,UNCONDITIONAL_CALL,true
a018787c,a048331c,UNCONDITIONAL_CALL,true
a018788c,a04a0874,UNCONDITIONAL_CALL,true
a018789c,a04a0874,UNCONDITIONAL_CALL,true
a01878ac,a04a0874,UNCONDITIONAL_CALL,true
a01878bc,a04a0874,UNCONDITIONAL_CALL,true
a01878cc,a04a0874,UNCONDITIONAL_CALL,true
a01878e0,a032e250,UNCONDITIONAL_CALL,true
a01878ec,a048744c,UNCONDITIONAL_CALL,true
a01878f8,a02980c4,UNCONDITIONAL_CALL,true
a0187984,a0489bec,UNCONDITIONAL_CALL,true
a01879dc,a0489bec,UNCONDITIONAL_CALL,true
a01879e0,a0186f3c,UNCONDITIONAL_CALL,true
a01879f0,a0483984,UNCONDITIONAL_CALL,true
a0187a04,a0450338,UNCONDITIONAL_CALL,true
a0187a2c,a029a7d8,UNCONDITIONAL_CALL,true
a0187a74,a045037c,UNCONDITIONAL_CALL,true
a0187a80,a0187310,UNCONDITIONAL_CALL,true
a0187a94,a02a70ec,UNCONDITIONAL_CALL,true
a0187a98,a02968f4,UNCONDITIONAL_CALL,true
a0187a9c,a0204818,UNCONDITIONAL_CALL,true
a0187aa0,a029b1f8,UNCONDITIONAL_CALL,true
a0187aac,a02a70ec,UNCONDITIONAL_CALL,true
a0187ac0,a02a70ec,UNCONDITIONAL_CALL,true
a0187acc,a02a70ec,UNCONDITIONAL_CALL,true
a0187ad0,a0499f3c,UNCONDITIONAL_CALL,true
a0187ae0,a02a70ec,UNCONDITIONAL_CALL,true
a0187ae4,a0499f80,UNCONDITIONAL_CALL,true
a0187af4,a02a70ec,UNCONDITIONAL_CALL,true
a0187af8,a0499fc0,UNCONDITIONAL_CALL,true
a0187b08,a02a70ec,UNCONDITIONAL_CALL,true
a0187b0c,a0499ef8,UNCONDITIONAL_CALL,true
a0187b1c,a02a70ec,UNCONDITIONAL_CALL,true
a0187b20,a049a110,UNCONDITIONAL_CALL,true
a0187b30,a02a70ec,UNCONDITIONAL_CALL,true
a0187b34,a049a150,UNCONDITIONAL_CALL,true
a0187b44,a02a70ec,UNCONDITIONAL_CALL,true
a0187b48,a049a190,UNCONDITIONAL_CALL,true
a0187b58,a02a70ec,UNCONDITIONAL_CALL,true
a0187b64,a02a70ec,UNCONDITIONAL_CALL,true
a0187b70,a02a70ec,UNCONDITIONAL_CALL,true
a0187b74,a029b72c,UNCONDITIONAL_CALL,true
a0187b78,a029b76c,UNCONDITIONAL_CALL,true
a0187b8c,a02a70ec,UNCONDITIONAL_CALL,true
a0187b98,a02a70ec,UNCONDITIONAL_CALL,true
a0187b9c,a029a824,UNCONDITIONAL_CALL,true
a0187ba0,a02978b0,UNCONDITIONAL_CALL,true
a0187bac,a0296b7c,UNCONDITIONAL_CALL,true
a0187bb8,a0296b8c,UNCONDITIONAL_CALL,true
a0187bbc,a0296b9c,UNCONDITIONAL_CALL,true
a0187bc0,a0187484,UNCONDITIONAL_CALL,true
a0187bc4,a01e6258,UNCONDITIONAL_CALL,true
a0187bdc,a01e5ce8,UNCONDITIONAL_CALL,true
a0187be0,a01e627c,UNCONDITIONAL_CALL,true
a0187bf0,a0186e3c,UNCONDITIONAL_CALL,true
a0187bf4,a0186ee8,UNCONDITIONAL_CALL,true
a0187c10,a02a70ec,UNCONDITIONAL_CALL,true
a0187c24,a0483c78,UNCONDITIONAL_CALL,true
a0187c38,a02a70ec,UNCONDITIONAL_CALL,true
a0187c40,a04a0874,UNCONDITIONAL_CALL,true
a0187c54,a02a70ec,UNCONDITIONAL_CALL,true
a0187c64,a032e280,UNCONDITIONAL_CALL,true
a0187c68,a048744c,UNCONDITIONAL_CALL,true
a0187c8c,a02a70ec,UNCONDITIONAL_CALL,true
a0187c90,a02980c4,UNCONDITIONAL_CALL,true
a0187c9c,a0487c20,UNCONDITIONAL_CALL,true
a0187cc4,a0197424,UNCONDITIONAL_CALL,true
a0187cd4,a02a70ec,UNCONDITIONAL_CALL,true
a0187ce4,a02a70ec,UNCONDITIONAL_CALL,true
a0187cf4,a02a70ec,UNCONDITIONAL_CALL,true
a0187d04,a02a70ec,UNCONDITIONAL_CALL,true
a0187d14,a02a70ec,UNCONDITIONAL_CALL,true
a0187d24,a02a70ec,UNCONDITIONAL_CALL,true
a0187d34,a02a70ec,UNCONDITIONAL_CALL,true
a0187d50,a02a70ec,UNCONDITIONAL_CALL,true
a0187d58,a047f944,UNCONDITIONAL_CALL,true
a0187d5c,a04805e8,UNCONDITIONAL_CALL,true
a0187d64,a0483984,UNCONDITIONAL_CALL,true
a0187d88,a02a70ec,UNCONDITIONAL_CALL,true
a0187d98,a02a70ec,UNCONDITIONAL_CALL,true
a0187da8,a02a70ec,UNCONDITIONAL_CALL,true
a0187dc4,a02a70ec,UNCONDITIONAL_CALL,true
a0187de0,a02a70ec,UNCONDITIONAL_CALL,true
```

## Переданные запросы

`get_program_info`, `list_segments`, `get_function` по `0xa0187e34`,
`get_xrefs_to(0xa018756c)`; disassemble `0xa04a1dbc` limit 100 и
`0xa03bc2bc`; `read_memory(0xa055c058,24)` и `(0xa0187e74,4)`.
Для `get_function_calls(0xa018756c)` переданы callees limit 30 с offsets
0/30/60/90, всего 113; переданные пары приведены выше.
Также disassemble `0xa018756c` offset 305 limit 35; decompile
`0xa0187310` и xref `0xa055b998`; decompile `0xa029b1f8`, `0xa029b194`;
disassemble `0xa02a6e3c` offset 65 limit 30 и чтение имени;
disassemble `0xa01e627c` offset 48 limit 28 и чтение имени.
