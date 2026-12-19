# MEM-01: регистрация RTOS SharePreview (2026-12-20)

## Результат и границы

**MEM-01 PARTIAL.** В marked RTOS найдена регистрация
`APPLIB_RPC_SVC_SHAREPREVIEW` с program `0x1000000c`, version 1.
**Исправление:** прежнее приписывание Linux program `0x10000004` было
ошибкой чтения и отменено. По последующему [endpoint-ID evidence](mem01-preview-id-contract-20261220.md)
Linux wrapper `FUN_000110c4` передаёт на импорт `ambaipc_clnt_create`
`r0=1`, `r1=0x1000000c`, `r2=1`; `1` в последующем
`ambaipc_clnt_call` — номер procedure. Константы Linux client-create и
RTOS registration совпадают на показанных статических границах.
Это не доказывает поведение библиотеки, доставку или runtime совместимость.

Связь с NetFifo payload, DSP retention или конкретным runtime ответом
не установлена. Авторски 14/20, подтверждено 9/20; аппаратный STOP
сохраняется. Документ сохраняет авторский результат по первичным экспортам,
без повторного исследования firmware или независимого аудита.
Предыдущий [Linux mapping slice](mem01-sharepreview-fields-20261220.md)
остаётся отдельным условным свидетельством.

## Source и регистрация

По `manifest.txt:1–4` source — marked RTOS
`F:\TEMP\opencode\yi-preserved-20261219\yi-localbusy-v2-2749r-marked.a9s`;
SHA-256 `38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`
проверен автором до и после. Raw ARM LE32 v7, runtime mapping
`a0100000..a0824f67`, file offset = VA − `a0100000`; metadata imageBase
`0` отдельно. Source hash при сохранении не пересчитывался.

`raw-scan.txt:56` фиксирует ASCII-строку
`APPLIB_RPC_SVC_SHAREPREVIEW` по VA `a05a8270`, file offset `004a8270`.
`registration-full.txt:1–2,19–39` содержит полный распознанный body
`FUN_a0247e54`, `a0247e54..a024802f`, entry offset `00147e54`,
`DECOMPILE_OK true`. Выбранные инструкции и bytes из этого экспорта:

```text
VA        offset    bytes     instruction
a0247fec  00147fec  702208e3  movw r2,#0x8270
a0247ff4  00147ff4  0b10a0e1  cpy r1,r11
a0247ffc  00147ffc  5a204ae3  movt r2,#0xa05a
a0248004  00148004  c102a0e3  mov r0,#0x1000000c
a0248018  00148018  a50a06eb  bl 0xa03caab4
```

`r11=1` задан на `a0247ec4`; полный экспорт показывает count 3 и три
8-byte записи с нулевыми auxiliary words. По **ранее установленной**
схеме dispatcher proc-minus-one, не по новому экспорту dispatcher:

| Proc | Target |
|---|---|
| 1 | `a0247a20` |
| 2 | `a024840c` |
| 3 | `a02478f4` |

Это статическая регистрация, не наблюдение доставки или runtime выбора.

## Полный выбранный proc 1 handler

`handler.txt:1–2,17–43,47–137` содержит распознанное полное тело
`a0247a20..a0247b8b`, entry offset `00147a20`, decompile true.
Response pointer берётся из `param_2+4`. При byte `[a1443d18]==0`
показанный путь вызывает очистку 24 байт; иначе выдаёт:

| Слово | Источник в показанном пути |
|---|---|
| `W0` | `[a1443d44]` |
| `W1` | `a04a3b24(W0)` |
| `W2` | `[a1443d3c]` |
| `W3` | `[a1443d38]` |
| `W4` | `a04a3b24(W3)` |
| `W5` | `[a1443d48]` |

Ключевой excerpt из `handler.txt`, bytes приведены в порядке файла:

```text
VA        offset    bytes     instruction
a0247a88  00147a88  0010d3e5  ldrb r1,[r3,#0x0]
a0247a90  00147a90  3900000a  beq 0xa0247b7c
a0247a9c  00147a9c  000093e5  ldr r0,[r3,#0x0]
a0247aa0  00147aa0  000084e5  str r0,[r4,#0x0]
a0247aa4  00147aa4  1e7009eb  bl 0xa04a3b24
a0247ac0  00147ac0  0d0084e9  stmib r4,{r0,r2,r3}
a0247ac8  00147ac8  157009eb  bl 0xa04a3b24
a0247ad4  00147ad4  100084e5  str r0,[r4,#0x10]
a0247ae8  00147ae8  143084e5  str r3,[r4,#0x14]
a0247b24  00147b24  1830a0e3  mov r3,#0x18
a0247b2c  00147b2c  003087e5  str r3,[r7,#0x0]
a0247b80  00147b80  1820a0e3  mov r2,#0x18
a0247b84  00147b84  98c40afa  blx 0xa04f8dec
```

Обе ветви задают response length 24 и нулевые два metadata words.
`a04a3b24` ранее рассмотрен как address-translation helper с динамическими
условиями; его callees/условия этим пакетом не расширены. Нельзя считать
эти значения наблюдённым Linux ответом или NetFifo payload.

## Метод, артефакты и проверка

Каталог:
`F:\TEMP\opencode\yi-preserved-20261219\mem01-preview-registration-20261220`.
`manifest.txt:5–15` содержит точные PowerShell invocations
`PreviewScan.py`, `PreviewOrigins.py`, `PreviewRegistration.java`,
`PreviewFull.java`, `PreviewHandler.java`; headless использует скопированный
изолированный `Z:\opencode\mem01-preview-registration-20261220\DcfIsolated`,
`-noanalysis -readOnly`. Временный проект на `Z:` — ограничение
долговременной воспроизводимости.

Raw scan — bounded ASCII и aligned A32 patterns; MOVW/MOVT пары в пределах
восьми instruction slots не проверяют reaching definitions. Thumb и иные
способы materialization не покрыты; instruction-like слово не обязательно
код. `origins.txt:7–8` также показывает кандидаты `0x10000004`, но сам
по себе raw scan не доказывает регистрацию или отсутствие других путей.

Все 14 SHA-256 из `manifest.txt:17–30` пересчитаны и совпали, включая:
`registration-full.txt` —
`8a725db63f269484e509ea11d33aaadf92fb4282a522a772436076fbbc557dac`,
`handler.txt` —
`94f0644df9c314df51eebcb758f7f3bccabcdb6a840a04fffbb529facdfa4743`.
Все три invocation logs показывают read-only; `full` и `handler` явно
показывают discard, `registration` — нет. В сохранённых logs совпадений
`SCRIPT ERROR`/`REPORT ERROR` не найдено. Hash-проверка не является
аудитом firmware.
