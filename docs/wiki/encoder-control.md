# Primary VideoEnc: методы LiveView и start/stop

## Источник и identity

Read-only Ghidra-продолжение `ses_d71f9f2b0ffehjx00555ho8Bpp`.
Exact marked 2749r, SHA-256
`38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`,
ARM LE, mapped `a0100000–a0824f67`. Все runtime-объекты ниже
описаны по инструкциям, не прочитаны как память работающей камеры.
Это переданная трасса инструмента, не полный raw JSON.

## Identity элемента и установка таблицы

`a021d274` создаёт primary encoder через `a03d2858`, output
`&a13c82d8`. На успешной ветви `a046fecc` возвращает primary object
`a19c9ec0`; тот же handle кладётся в конфигурацию liveview.
`a03d2b88` / `a045be3c` копируют handles в composite array `object+0x44`.
Это handle encoder-элемента, не FIFO handle.

Setter VideoEnc:

```text
a046ffd8 24380ae3 movw r3,0xa824
a046ffe0 78304ae3 movt r3,0xa078
a046ffe8 043084e5 str  r3,[r4,4]
a046ffec 004084e5 str  r4,[r4]
a046fff4 0810c4e5 strb r1,[r4,8]
```

Для выбранного primary element `[element+4]=a078a824`.
Условны успех create/composite и сохранность handles/полей.
Таблицы остальных элементов здесь не разрешены.

| Поле таблицы | Raw LE | Цель ARM | Условное использование composite |
|---|---|---|---|
| `+08` | `a4ea46a0` | `a046eaa4 → a03d4a68 → a03d4b00` | Start при mode `+0x3c==0` |
| `+0c` | `8ce446a0` | `a046e48c → a03d2c24 → a03d2c88` | Stop mode 0 / start mode 1 |
| `+10` | `74f646a0` | `a046f674` | Stop mode 1 |

`a046eaa4` и `a046e48c` — `B` thunks, не отдельные вызовы с новым LR.

## Start: от composite к очереди

`a021e1a0` вызывает `a045c200([a13c8224],0x80000000)`
на `a021e1d0`. Среди guards: handle ненулевой, composite byte `+5==1`,
элемент существует. Для mode 0:

```text
a045c2dc ldr r0,[r7,4]!
a045c2e0 mov r1,r6            ; 0x80000000
a045c2e8 ldr r2,[r0,4]
a045c2ec ldr r2,[r2,8]
a045c2f8 blx r2
```

Для primary это разрешается в `a046eaa4`.
`a03d4a68` проверяет состояние/активность; `a03d4b00`
отправляет `{0,*element,0x80000000,0}` в очередь `a19c9e80`
(literal `a046eb6c`, send `a046ead8 → a03bc598`).
При успешной отправке и отрицательном втором аргументе ожидается byte
`object+9==2` с пределом 500 итераций; возможен timeout.
Единицы времени не присваиваются по числу итераций.

Это **постановка start-запроса и ожидание состояния**, не подтверждение
выдачи кадров или старта DSP. Связь именно command `0x49` с этой
ветвью опирается на предыдущий dispatch-разбор, в этом срезе не повторялась.

## Stop и callback composite

`a021e218 → a045c32c(...,0xc0000000)` имеет свои guards,
в том числе composite state `+6`. Выбор методов:

```text
a045c394 ldr r2,[r0,4]
a045c398 ldr r2,[r2,0xc]
a045c3a4 blx r2
a045c444 ldr r2,[r0,4]
a045c448 ldr r2,[r2,0x10]
a045c454 blx r2
```

`a03d2c88` условно отправляет сообщение типа 1 и при отрицательном
аргументе ограниченно ожидает остановочное состояние.
`a046f674`, если `a0461140(object+0x88)==0`, посылает тип `0x19`;
при отрицательном аргументе ожидает state 3.

После успешного обхода composite устанавливает state bytes `+6/+7`.
Ненулевой callback `+0x84` вызывается с event `0x0200000f` и состоянием
1 для start / 0 для stop. Это callback composite, **не доказанное
RPC 14 событие** из [старого dispatch-среза](evidence/rtos-start-dispatch-20261219.md).
[Новый срез происхождения](evidence/rtos-composite-callback-20261219.md)
условно связывает writer поля `+0x84` с target `a021cc7c` и отправкой
`0x10010001` при состоянии 1. Это не callback NetFifo `a0243d48`;
косвенная или асинхронная связь с RPC 14 не исключена.
[Маршрут события](evidence/rtos-event-10010001-route-20261219.md)
условно прослежен через очередь `a13a2200` до вызова application `+0x28`;
цель зависит от runtime `A[I]` и не отождествлена с RPC 14. Доставка и
синхронное выполнение не предполагаются.
[Регистрация application](evidence/rtos-app-dispatch-registration-20261219.md)
уточняет начальный условный `I=0` target `a01002d0`; отдельная запись
содержит `a0113808`, но её выбор при `I=1` не доказан.
[Последующий срез callbacks](evidence/rtos-event-10010001-apps-20261219.md):
при `I=0` тело возвращает `0xffffffff` без пересылки; при условном `I=1`
событие направляется как команда 5 к условному target `a0129954`. Это не
прямая команда `0x49` и не исключение косвенной связи с RPC 14.
[Выбранный путь команды `0x49`](evidence/rtos-command49-selected-field-20261219.md)
при достаточных условиях связывает отдельный table entry с полем composite
`O+0x84`. Его target отличается от callback RPC 14; косвенная асинхронная
связь не исключена, runtime доставка не наблюдалась.
[Источник RPC 14](evidence/rtos-rpc14-source-callback-20261219.md):
Linux `ReportStatus(1)` условно направляется к отдельному RTOS callback
`a0243d48`; связь запуска encoder по `0x49` с предшествующей Linux-операцией
пока не установлена. Доставка и сохранность регистрации — предпосылки.
[Linux guard перед ReportStatus](evidence/linux-reportstatus-create-guard-20261219.md)
уточняет локальную операцию: выбранный GetDefaultCFG/Create-путь при
условном успехе возвращает 0 отдельно от ненулевого handle; после вызова
ReportStatus флаг устанавливается без проверки его результата. Прямой
проверки старта DSP или полученного кадра в этом срезе нет.
[Авторский синтез RTOS-02](evidence/rtos02-author-synthesis-20261219.md)
оставляет открытым происхождение trigger и track metadata Linux Create от
encoder/start по `0x49`; различие прямых callbacks не исключает асинхронный мост.

## Оставшаяся статическая граница

Нужно разрешить receive/dispatch очереди `a19c9e80`, обработку типа 0,
нижний DSP API и запись state 2. Пока не установлены альтернативные
writers method fields или таблицы других composite elements.
Runtime-успех не требуется для доказательства локального перехода,
но и не следует из него.

Ghidra repro: decompile `a021d274`, `a03d2b88`, `a045be3c`,
`a046fecc`, `a045c200`, `a045c32c`, `a03d4b00`, `a03d2c88`,
`a046f674`; disassemble `a046fecc` offset 35 limit 55,
`a045be3c`, `a045c200`, `a045c32c`, `a046eaa4`, `a046e48c`;
`read_memory(a078a824,80)`, `read_memory(a046eb6c,4)`.
Изменений базы Ghidra и аппаратных операций не было.

## Worker type 0 → vendor Liveview API

Продолжение той же сессии установило receive и dispatch.
`a046fa5c` создаёт очередь `a19c9e80` с элементом `0x10`:
`a046fbb4 add r0,r4,0x100`, `a046fbb8 mov r2,0x10`,
`a046fbbc bl a03bc534`. Создаваемая задача `Mw_VideoEncodeTask`
имеет entry `a046ec00` (`a046fc04/a046fc14` формируют адрес,
`a046fc28 → a03bc2bc`).
Literal sender `a046eb6c` и receiver `a046f4a0` равны
`809e9ca1` LE, то есть одному queue object.

```text
a046ec44 ldr r0,[a046f4a0]
a046ec48 add r1,sp,0x18
a046ec4c movw r2,0xbb8
a046ec50 bl  a03bc56c
a046ec54 cmp r0,0
a046ec58 bne a046ec44
a046ec5c ldr r3,[sp,0x18]
a046ec60 cmp r3,0x20
a046ec64 ldrls pc,[pc,r3,lsl 2]
```

Для type 0 `[a046ec6c]=a046f070`:
`a046f070 ldr r0,[sp,0x1c]`, `a046f074 ldr r1,[sp,0x20]`,
`a046f078 bl a046ceb4`. Затем общий путь через `a03d2bec`
уменьшает счётчик, не передаёт DSP API return отправителю сообщения.

### Primary и вторичная ветви имеют разные state

Если byte `object+0x44!=0`, `a046ceb4` сразу пишет state `+9=2`
и возвращает 0. Это не primary-ветвь.
Для primary (`+0x44==0`) после конфигурационного пути:

```text
a046d654 mov r1,r5
a046d658 mov r0,1
a046d65c bl  a02c598c       ; строковый anchor AmbaDSP_LiveviewCtrl
a046d660 mov r0,0          ; DSP return перезаписывается
a046d664 mov r5,1
a046d668 bl  a04718a4
a046d670 strb r5,[r4,9]    ; primary state = 1, НЕ 2
```

Имя API основано на строке `a05c7284`. Его вызов не означает
успешный аппаратный старт: результат здесь не проверяется.

Primary state 1 → 2 пишет отдельный callback `a046f4d8`,
зарегистрированный `a02c11b0(9,a046f4d8)` на пути create:

```text
a046f4e8 ldrb r3,[r4,0x149] ; a19c9ec9 = primary+9
a046f4ec cmp r3,1
a046f4f0 beq a046f518
...
a046f51c mov r2,2
a046f520 strb r2,[r4,0x149]
```

Это условный writer при доставке зарегистрированного event 9.
Источник hardware message → event 9 ещё не разобран; его нельзя
отождествлять с bits-manager событиями 4/5.

### Что именно ожидает вызывающий

Send с аргументом ожидания 0 может вернуть неноль; cleanup и результат
`-1`. После успешного send для flags `0x80000000` sender опрашивает
state 2 максимум 500 раз, с delay argument 10 на итерацию
(единицы не установлены). State 2 даёт 0; исчерпание — `-1`.
Это условие ожидания sender, не возврат `AmbaDSP_LiveviewCtrl`.

Таким образом закрыт **условный статический путь до vendor DSP API**
и разделены первичный state 1 и асинхронный state 2.
Фактические DSP execution и кадры не наблюдались.

Repro дополнения: decompile `a046fa5c`, `a046ec00`, `a046ceb4`,
`a02c598c`, `a046f4d8`, `a03d4b00`, `a03d2bec`, `a046fecc`;
disassemble `a046fa5c` offset 65 limit 80, `a046ec00` offset 0
limit 65 и offset 285, `a046ceb4` offset 0 limit 65 и offset 480,
`a046f4d8` offset 0 limit 40, `a03d4b00`;
чтения `a046ec6c,16`, `a046eb6c,4`, `a046f4a0,4`.
