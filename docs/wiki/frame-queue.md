# UVC: локальная очередь кадров

## Идентичность и граница

Источник: read-only Ghidra MCP, отчёт сессии
`ses_d71f9f2b0ffehjx00555ho8Bpp`. Это сохранённый пересказ адресных
результатов инструмента, не полный JSON и не независимая сверка координатором.
Exact marked 2749r: SHA-256
`38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`,
ARM LE v7, mapped `a0100000–a0824f67`, metadata image base `0`.
В данном проходе хеш подтверждён только метаданными; независимый хеш файла
сохранён в [исходном evidence](evidence/rtos-map-initial.md).

## Условная статическая цепочка

[Авторский whole-edge ledger RTOS-03](evidence/video-frame-contract-ledger-20261219.md)
сводит producer/consumer, поля, guards и первичные байты заявленных рёбер.
Авторский статус `COMPLETE_PENDING`; внешний DSP producer, успех Peek и
runtime остаются предпосылками или вне среза. Последующий ledger также
уточнил [третий аргумент USB submit](evidence/usb-submit-20261219.md#caller-и-аргументы)
на `0x64` вместо ранее указанного `0x100`; единицы неизвестны.

1. `a0233608 → a02337bc → a03bc534` создаёт очередь `a142fa30`
   с элементом `0x14` байт и 128 элементами. Wrapper `a03bc548`
   переводит размер в слова через `lsr #2`.
2. `a0233508`, при `[a142fb60]==0`, передаёт `a0233434`
   в поле `+0x0c` регистрационной конфигурации для `a04509dc`
   (`a02335a0–a02335c4`). Назначение по строке: `uvcd_fifo_start`,
   значение `VideoEncPri`; происхождение callback-данных этим не доказано.
3. Callback вызывает `a02333d4` на `a0233500`. Тот собирает пять слов
   и вызывает `a03bc598` на `a0233404` для той же очереди.
4. Consumer `a0232e90` при своих guards вызывает
   `a03bc56c(a142fa30, sp+0x14, 3000)` на `a0232f28`.
   После нулевого результата `a0232f38` читает размер из `sp+0x20`,
   то есть из смещения `+0x0c` полученного элемента.

Guards consumer: активный `[a142fb50]`, ненулевой результат `a04b2e58`,
ненулевые `[a142fb74]` и `[a142fb68]`, формат `[a142fa28]!=6`.
Единицы параметра ожидания 3000 здесь не устанавливаются.
Runtime-адрес очереди лежит вне mapped raw; её текущее содержимое не читалось.

## Layout локального элемента

Ширина всех полей — 32 бита. Producer: `str` в
`a02333e0–a0233400`; consumer: `ldr` и ветви в `a0232f38–a0232f88`.

| Смещение | Producer `a02333d4` | Использование consumer |
|---|---|---|
| `+00` | аргумент 1, `r0` | Начальный адрес копирования |
| `+04` | аргумент 3, `r2` | Второй источник при wrap |
| `+08` | аргумент 4, `r3` | Граница для проверки wrap |
| `+0c` | аргумент 2, `r1` | Размер payload |
| `+10` | аргумент 5, со стека | В разобранном consumer не использован |

При размере не более `0x100000` consumer копирует payload после двух байтов
заголовка и передаёт `size+2` на `a0232fe0`. При `start+size<=boundary`
копирование единое через `a0233144`; иначе вызовы `a0232fb8` и
`a0232fcc` копируют две части. При превышении лимита этот submit
пропускается, но последующий `a0451c94(handle,1)` остаётся на пути.

Этот контракт не утверждает корректность runtime-адресов, арифметики или
доставки USB. Он описывает чтения и записи локального сообщения.

## Что исключено и что осталось

Пять слов сообщения **не являются автоматически peek-descriptor или
USB request**. Поля `peek+0x18` и поля объекта, загружаемого из
`request+8`, нельзя переносить сюда. См. [USB submit](usb-submit.md).

Последующий разбор установил происхождение аргументов из peek entry ниже.
Не установлен механизм вызова callback из конкретного encoder/NetFifo
producer. Это статический пробел, не требование пробы камеры.

## Peek entry → локальное сообщение

Источник: продолжение той же сессии, после повторного чтения raw.
Первоначальная ручная адресация и значение sentinel в отчёте были
ошибочны; ниже приведена исправленная последовательность. Прежняя
ошибочная таблица в wiki не сохранялась.

Peek `a0451960` вызывается на `a0233470` и возвращает указатель `D`
через локальное слово `sp+0x0c`. Для успешной соответствующей ветви:

```text
a02334b8 0c309de5 ldr   r3,[sp,0xc]    ; D
a02334bc ff24e0e3 mvn   r2,0xff000000  ; RESULT 0x00ffffff
a02334c0 181093e5 ldr   r1,[r3,0x18]   ; размер
a02334c4 020051e1 cmp   r1,r2
a02334c8 eeffff0a beq   a0233488
a02334cc 1020d3e5 ldrb  r2,[r3,0x10]
a02334d0 012042e2 sub   r2,r2,1
a02334d4 020052e3 cmp   r2,2
a02334d8 eaffff8a bhi   a0233488
a02334dc 142a0fe3 movw  r2,0xfa14
a02334e0 48cb0fe3 movw  r12,0xfb48
a02334e4 42c14ae3 movt  r12,0xa142
a02334e8 00e0a0e3 mov   lr,0
a02334ec 42214ae3 movt  r2,0xa142
a02334f0 140093e5 ldr   r0,[r3,0x14]
a02334f4 002092e5 ldr   r2,[r2]
a02334f8 00309ce5 ldr   r3,[r12]
a02334fc 00e08de5 str   lr,[sp]
a0233500 b3ffffeb bl    a02333d4
a0233504 d4ffffea b     a023345c
```

`MVN` инвертирует immediate: sentinel здесь **`0x00ffffff`**,
не `0xff000000`. `SUB` не меняет flags; `CMP` и unsigned `BHI`
допускают только байт `D+0x10` равный 1, 2 или 3.

| Поле peek entry | Ширина | Переход в сообщение |
|---|---|---|
| `+10` | 8 бит | Фильтр 1–3 |
| `+14` | 32 бита | `r0 → queue+00`: адрес payload |
| `+18` | 32 бита | `r1 → queue+0c`: размер payload |
| `+1c` | Не установлена | В этой ветви не читается |

Остальные поля сообщения: `queue+04=[a142fa14]`,
`queue+08=[a142fb48]`, `queue+10=0`.
Peek вычисляет entry как `base + index*0x20`:
`a0451a80 ldr r9,[r4,0x80]`,
`a0451a98 add r12,r9,r2,lsl 5`,
`a0451aa4 str r12,[r6]`. Это отдельный объект от пятисловного сообщения.

Регистрация callback подтверждена `a0450bcc ldr r3,[r7,0xc]`,
`a0450bd0 str r3,[r4,0xa4]`. Invoker поля FIFO object `+0xa4`
остаётся не найден. Источник указателя и поля peek установлены
условно при достижении callback; конкретный encoder/DSP producer не доказан.

Дополнительное воспроизведение: `read_memory(a0233490,120)`;
`get_function_calls(a0451960,direction="callers",limit=10)`;
`get_function_calls(a02333d4)`; disassemble `a04509dc` offset 95 limit 55,
`a0451960` offset 35 limit 100. На callback `a0233434` функция не
определена, поэтому использованы ARM-байты, не function-level disassembler.

### Независимая сверка peek ABI

Verifier `ses_d71f5f6cbffeuWLQhf2Yb3YbCL` отдельно сверил хеш actual raw,
байты и относительные A32-переходы. Подтверждены peek callsite `a0233470`,
sentinel `0x00ffffff`, фильтр 1–3, все пять аргументов,
`a0233500 → a02333d4`, producer layout и consumer length `+0x0c`.
**PASS — статическая сверка этих фрагментов**, не выполнение callback,
producer или устройства. Это переданный независимый результат.

## Запись FIFO entry и найденный invoker

Продолжение Ghidra-сессии установило реальные косвенные вызовы поля
FIFO object `+0xa4`. Имена `AmpFifo_WriteEntry` / `AmpFifo_SyncWritten`
используются по переданному разбору, не как доказательство runtime-события.

`a0452254` копирует входной descriptor в slot шага `0x20`:

```text
a04523c0 802281e7 str  r2,[r1,r0,lsl 5]
a04523d8 18e095e5 ldr  lr,[r5,0x18]
a04523e0 143095e5 ldr  r3,[r5,0x14]
a04523e4 1cc095e5 ldr  r12,[r5,0x1c]
a04523e8 18e088e5 str  lr,[r8,0x18]
a04523f4 143088e5 str  r3,[r8,0x14]
a04523fc 1cc088e5 str  r12,[r8,0x1c]
a0452428 f869c4e1 strd r6,r7,[r4,0x98]
```

Это восемь слов FIFO descriptor, не пять слов локальной UVC-очереди.
После записи выбор зависит от `object+0x10`:

```text
a0452450 ldr r12,[r4,0x10]
a0452454 cmp r12,0
a0452458 beq a0452770
a045245c ldr r0,[r10,4]
a0452460 mov r1,r5
a0452464 bl  a044e8d4
```

Ненулевая ветвь передаёт объект из `[r10+4]`, **не автоматически исходный
объект r4**. В нулевой ветви сообщение `0x04000002` содержит указатель
объекта и копию descriptor; send `a04527b8 → a03bc598`, очередь
`a19662bc` (literal `a0452b64`: `bc6296a1`).
`a045037c` создаёт очередь и task entry `a044f05c`.
Callsite `a044f5b4 → a044e8d4` найден, но соответствие dispatcher ветви
этому сообщению ещё не восстановлено.

### Sync → callback виртуального FIFO

При входном `object+0x10==0` sync `a044e8d4` обходит виртуальные FIFO
с шагом `0xf8`. Выбирается активный объект с тем же identifier `+8`
и `+0xc4==0`, в его slot копируются восемь слов и обновляется счётчик.

Для обычной записи (`slot+0x18 != 0x00ffffff`,
`byte[slot+0x10] != 0xff`, нулевой остаток проверки `a0506f38`)
после проверки callback:

```text
a044ee58 ldr r3,[r10,0xa4]
a044ee5c cmp r3,0
a044ee60 beq a044ec90
...
a044ee90 mov r2,r8
a044ee94 mov r1,r4             ; 0x04000002
a044ee98 ldr r3,[r10,0xa4]
a044ee9c mov r0,r10
a044eea0 blx r3
```

Аргументы: выбранный virtual FIFO, event `0x04000002`, указатель
на локальное слово `[virtual_fifo+0xac]+1`. Если это зарегистрированный
UVC FIFO и поле не изменено, цель — `a0233434`.
Другие найденные event: `0x04000001` на `a044f024` для sentinel
или type `0xff`; `0x04000005` на `a044ef1c` при признаке полного FIFO.
Это не исчерпывающий каталог callbacks.

**Не склеено в безусловную цепь:** равенство исходного объекта
и объекта `[r10+4]`, dispatcher очереди и конкретный encoder writer
требуют отдельного доказательства. Найденный invoker закрывает вопрос
о существовании вызова `+0xa4`, но не доказывает конкретный runtime producer.

Воспроизведение: decompile `a0452254`, disassemble offset 55 limit 115
и offset 325 limit 65; decompile `a044e8d4`, disassemble offset 365
limit 65; callers `a044e8d4`; decompile `a045037c`;
`read_memory(a0452b64,4)`. Координатор сохранил переданный отчёт,
не повторял весь разбор независимо.

## Уточнение identity и закрытие dispatcher-ребра

Последующее чтение начала `a0452254` установило:
`a045225c ldr r4,[r0,4]`, `a0452264 mov r10,r0`.
Следовательно `r4` и последующая загрузка `[r10+4]` берутся из
одного handle. Это identity на статическом пути при сохранности handle,
не гарантия отсутствия runtime-изменения.

Прямая ветвь при `O+0x10!=0` передаёт `O`, sync повторно проверяет
`O+0x10` на `a044e958` и использует свою ненулевую ветвь.
Очередная ветвь при `O+0x10==0` посылает тот же `O`:
`a0452788 ldr r6,[r10,4]`, `a04527a4 str r6,[sp,0x6c]`;
event `0x04000002` записывается в `sp+0x68`.
Это разные условия, не один безусловный путь.

Raw task dispatcher:

```text
a044f0bc 2ab5fdeb bl  a03bc56c
a044f0c0 40309de5 ldr r3,[sp,0x40]
a044f0c4 810353e3 cmp r3,0x04000002
a044f0c8 3701000a beq a044f5ac
a044f5ac 44009de5 ldr r0,[sp,0x44] ; O
a044f5b0 48108de2 add r1,sp,0x48  ; descriptor copy
a044f5b4 c6fcffeb bl  a044e8d4
```

Это закрывает ребро queue event → sync. При обработке sync повторно
читает `O+0x10`; обход виртуальных FIFO выбирается, если поле остаётся
нулевым на этот момент. Время между потоками не моделировалось.

### Один найденный writer, пока не UVC producer

`a04581a0`, строковый anchor `TranscodeBitstreamRdyHandler`,
готовит descriptor на `sp+8`:

```text
a04581fc ldr lr,[r4,0x24]
a0458200 ldr r2,[r4,0x18]
a0458214 str lr,[sp,0x20] ; D+0x18 = input+0x24
a0458218 str r2,[sp,0x1c] ; D+0x14 = input+0x18
a0458224 bl  a0452254
```

Это реальный producer для FIFO API, но identity его handle с UVC base FIFO
не установлена. Нельзя называть его обычным UVC encoder producer.
Распознанные callers WriteEntry включают `a03e8780`, `a03ec90c`,
`a03eca6c`, `a0458224`, `a045eaac`, `a045faa0`, `a04722c0`,
`a0479054` и семь callsites без определённой функции caller.

Координатор независимо прочитал exact raw Python-скриптом, проверил SHA-256,
10 ожидаемых слов dispatcher/writer и A32 relative branch arithmetic:

```text
a044f0bc 2ab5fdeb target=a03bc56c link=1 cond=e
a044f0c8 3701000a target=a044f5ac link=0 cond=0
a044f5b4 c6fcffeb target=a044e8d4 link=1 cond=e
a0458224 0ae8ffeb target=a0452254 link=1 cond=e
RAW_ASSERTIONS_PASS 10
```

Метод: `Path(raw).read_bytes()`, SHA-256; срез каждого слова по
`address-0xa0100000`; target = `address+8+(sign_extend(imm24)<<2)`.
Это независимая проверка перечисленных байтов и целей, не всех
интерпретаций. Ghidra-продолжение: чтения `a044f0a0,80`,
`a044f580,72`; disassemble `a0452254` offset 0 limit 35 и
`a04581a0`; callers `a0452254`. Следующий вопрос — обычный encoder
writer и identity его base FIFO с виртуальным FIFO UVC.

## Обычный VideoEnc producer и primary identifier

Последующий разбор нашёл обычный VideoEnc callback `a046ca94`,
а не transcode-путь. `a0460ec4` регистрирует `a0460754` для событий
4 и 5; обработчик вызывает bits-manager callback по индексу `input[1]`
с event `0x1f` и исходным input. На пути успешного VideoEnc create
`a04611cc` регистрирует `a046ca94`, если соответствующий слот пуст.

```text
a046cae4 241092e5 ldr r1,[r2,0x24]    ; input size
a046cb10 28108de5 str r1,[sp,0x28]    ; D+0x18
a046cb60 043094e5 ldr r3,[r4,4]       ; stream index
a046cb64 063d83e2 add r3,r3,0x180
a046cb68 182094e5 ldr r2,[r4,0x18]    ; input address
a046cb6c 023083e2 add r3,r3,2
a046cb70 10108de2 add r1,sp,0x10      ; D
a046cb74 030195e7 ldr r0,[r5,r3,lsl 2]
a046cb78 24208de5 str r2,[sp,0x24]    ; D+0x14
a046cb7c b495ffeb bl  a0452254
```

Здесь `r4` сохранён из callback-аргумента `r2`, `r5=a19c9d80`;
handle читается по `a19c9d80+(input[1]+0x182)*4`.
Для stream index 0 ячейка handle — `a19ca388`, не прочитанное runtime
значение. Sentinel размера `0x00ffffff` обрабатывается отдельно.

### Почему base и UVC virtual FIFO связаны

В `a046fecc` создаётся base FIFO: `config[0]=encoder_object`,
`config[2]=0`, handle сохраняется в указанную таблицу stream.
Подготовка config на `sp+8`:

```text
a04701e8 10208de5 str r2,[sp,0x10] ; config+8 = 0
a04701ec 08408de5 str r4,[sp,8]    ; config+0 = encoder object
a0470204 f481ffeb bl  a04509dc
```

Для primary encoder object — `a19c9ec0`. Создание primary:
`a021d274 → a03d2858 → a046fecc`, output `&a13c82d8`.
UVC `a0233508` использует `config[0]=[a13c82d8]`, `config[2]=1`
и callback `a0233434`. При успешном primary-create и сохранности output
оба identifier равны primary encoder object.

Это **два различных FIFO-объекта с общим identifier**, не один handle.
`a04509dc` ищет base FIFO по равенству identifier. Вместе с dispatcher
и callback выше установлен условный путь:

```text
VideoEnc callback → D(address=input+18,size=input+24)
→ base FIFO WriteEntry → FIFO task → SyncWritten
→ соответствующий UVC virtual FIFO → callback → Peek
→ пятисловная UVC queue → sender → USB submit
```

Условны успешное создание, совпадение identifier, стабильность объектов,
guards каждого перехода и наличие записей. Это статическая цепочка,
не доказательство работающего encoder/DSP или USB completion.

Координатор отдельно сверил 13 raw-слов producer/config и relative targets:

```text
a046cb7c b495ffeb target=a0452254
a0470204 f481ffeb target=a04509dc
VIDEOENC_RAW_ASSERTIONS_PASS 13
```

Выборочная сверка не подтверждает все косвенные registrations независимо.
Ghidra repro: чтения `a046ca94,160`, `a046cae4,64`, `a046cb60,48`;
decompile `a0460754`, `a0460ec4`, `a04611cc`, `a046fecc`,
`a021d274`, `a03d2858`, `a0233508`; disassemble `a046fecc`
offset 170 limit 100; callers `a0452254`. Callback не оформлен функцией,
поэтому инструкции producer восстановлены из raw.

Принадлежность NetFifo того же identifier не следует из имени сервиса;
это отдельный RPC-контракт и его запросы.

## Воспроизведение

`get_program_info`, `list_segments`; disassemble/decompile:
`a0233608`, `a03bc534`, `a0233508`, `a02333d4`, `a0232e90`.
`get_function_calls(a02333d4)` показывает callsite `a0233500` с
`caller: null`: участок callback не оформлен как функция Ghidra.
Изменения базы и аппаратные операции не выполнялись.
