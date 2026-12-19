# USB settings: строки, state и GUI index

## Источник и охват

Read-only Ghidra-отчёт `ses_d71f8ec8fffe8CP63ZMZ7s8DVK`.
Exact marked 2749r, SHA-256
`38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`,
ARM LE v7, mapped `a0100000–a0824f67`.
Имена `rec_connected_cam_tpctrl_set_usb_configure`,
`settings_set_usb_configure`, `settings_set_gui_usb_configure`
основаны на строках журнала, не исходных символах.
Это переданная адресная трасса, не полный JSON Ghidra или runtime-проба.

## Три различных значения: index и два поля

Таблица `a06aaf5c`, stride `0x80`:

| Index | Адрес строки | Строка | State `P+0x137` | USB selector `P+0x77` |
|---|---|---|---:|---:|
| 0 | `a06aaf5c` | `led` | 2 | 0 |
| 1 | `a06aafdc` | `storage` | 0 | 0 |
| 2 | `a06ab05c` | `uart_car` | 1 | 2 |

`P=*[a1055cd4]`. Индекс таблицы, поле `+0x137` и selector
`+0x77` **не являются одним enum**.

`a0169a60(index)` сравнивает с текущим через `a01699e4`.
При равенстве возвращает 1; иначе `a0169aa4` вызывает
`a01508bc(table+index*0x80,1)` и возвращает 0, не propagates setter result.
Границы индекса этим срезом не установлены.

`a01508bc → a014a304` выбирает строку и изменяет поля:

```text
a014a3f0 cmp  r0,1
a014a3f8 mov  r1,1
a014a3fc mov  r2,2
a014a400 strb r1,[r3,0x137]
a014a404 strb r2,[r3,0x77]
```

Это uart_car-ветвь. Если `P+0x137` уже равно цели,
запись selector и переключающие вызовы пропускаются.
При изменении вызываются `a01988f8`, `a0198a2c(new_state)`,
`a018c6d8` без подтверждения успешного stop/start.
State 2 имеет строковый anchor `LED`; меньшие значения —
storage/CAR_UART с собственными guards и отложенными действиями.

## GUI-синхронизация и уведомление

`a0154954` превращает `P+0x137` обратно в строку;
`a01453f8` ищет её в той же таблице и обновляет GUI byte
`a0fbc19e` индексом. Неизвестная строка даёт `0xff`.
Изменение вызывает `a011fe04(0xca)`.
Отдельная синхронизация `a016b704` пишет GUI byte через `a01699e4`.

При успешном изменении `a01508bc` также вызывает
`a0155800(0x21,value,1,0)`, формируя сообщение со строкой
`setting_changed`. Его доставка конкретному UI consumer не доказана.

## Независимый USB consumer

`a0192474` при ненулевом аргументе читает тот же selector:

```text
a019254c ldr  r3,[r3]      ; P
a0192550 ldrb r4,[r3,0x77]
a0192554 cmp  r4,0
...
a019256c cmp  r4,3
a0192570 beq  a0192644
```

| Selector | Ветвь |
|---:|---|
| 0 | `a022f3c8(1)`, `a022f364`, `a017575c`, `a022f4b4` |
| 2 | Строка `[USB UART START]`, `a0231fc8`, `a02965c0(1)` |
| 3 | Строки `USB_MODE_UVC Detect Start/Stop`, callback event `0xf0ff0139`, затем `a0233608` |

Найденный settings setter пишет 0 или 2, **но не 3**.
Нельзя утверждать, что выбор одной из трёх строк включает webcam/UVC.

## Точные незавершённые рёбра

- UI event/menu item → `a0169a60`: распознанные callers/xrefs входа
  не найдены, косвенная таблица ещё не разрешена.
- Setter/setting_changed → `a0192474`: отдельные callers из
  `a019d1e0` не доказывают эту последовательность.
- Writer selector 3 и пользовательский путь к нему не установлены.

Это условный state-path, не инструкция для действий с камерой.
Repro: `get_program_info`; strings filter `usb`;
xrefs строк `a054c65c`, `a054ef80`, `a05531b8`;
`read_memory(a06aaf5c,384)`; decompile/disassemble `a0169a60`,
`a01508bc`, `a014a304`, `a01453f8`, `a0192474`.
База Ghidra и устройство не изменялись.

Координатор отдельно прочитал три строки из exact raw по
`address−0xa0100000`, проверив SHA-256 файла: **UI_STRING_PASS 3**.
Это подтверждает raw-строки и stride, не все setters или входной UI event.

## Menu descriptor и косвенный setter

Последующее чтение нашло запись со строкой `MENU_SETUP_USB_CONFIGURE`
на `a06a3c98`. Если считать её началом записи:

| Offset | Адрес слова | Значение |
|---|---|---|
| `+50` | `a06a3ce8` | `a0fbc19e`, GUI index |
| `+54` | `a06a3cec` | 3 |
| `+58` | `a06a3cf0` | `a069cf74` |
| `+5c` | `a06a3cf4` | `a069cc74` |
| `+60` | `a06a3cf8` | `a0134d9c`, wrapper |

Назначение соседних слов `+54..+5c` не присваивается по догадке.
Wrapper не оформлен Ghidra как функция, но raw содержит:

```text
a0134da8 mov r4,r0
...
a0134dc8 mov r1,0
a0134dcc mov r2,0x66
a0134dd0 mov r0,0x1f
a0134dd4 bl  a01321c0
a0134dd8 mov r0,r4
a0134ddc bl  a0169a60
a0134de0 mov r0,0
a0134de4 pop {r4,pc}
```

Это закрывает materialized callback → wrapper → settings setter.
Не закрыты общий menu dispatcher, источник `r0` при касании и условия
видимости записи. Отсутствие direct xrefs раньше не было доказательством
отсутствия caller.

## Отдельная командная ветвь записывает selector 3

В exact marked raw `a056b57c` указывает на строку `usb_mode`
(`a0550a54`), следующее слово `a056b580` — handler `a01a8e88`.
Строки: `msc`, `amage`, `uart`, `uvc`, usage `usb_mode [msc/amage/uart/uvc]`.
Это описание обнаруженной командной таблицы, не предложение запускать её.

Raw handler, не оформленный Ghidra как функция:

```text
a01a8f30 movw r1,0x953c
a01a8f38 movt r1,0xa056
a01a8f3c blx  a04f9744      ; сравнение с "uvc"
a01a8f40 cmp  r0,0
a01a8f44 bne  ...
a01a8f48 movw r3,0x5cd4
a01a8f4c mov  r2,3
a01a8f50 movt r3,0xa105
a01a8f54 ldr  r3,[r3]
a01a8f58 strb r2,[r3,0x77]
```

После общей ветви есть вызов `a018c6d8` на `a01a8ee4` и печать
`usb_mode %s done!`. **Writer selector 3 найден**, но это не writer
трёхстрочного меню. Фактическая регистрация команды и её выполнение
не исследованы. Принадлежность этих байтов stock-original отдельно
не сверялась; они не называются ни подтверждённо stock, ни патчем.

Координатор независимо прочитал exact raw и подтвердил пять слов:
GUI pointer, wrapper pointer, command name/handler pointers,
`a0134ddc=eb00d31f`; A32 target вычислен как `a0169a60`.
Также прочитаны raw writer words:

```text
a01a8f48 d43c05e3
a01a8f4c 0320a0e3
a01a8f50 05314ae3
a01a8f54 003093e5
a01a8f58 7720c3e5
```

Это выборочная сверка таблиц/ветви, не доказательство UI-доступности UVC.
Repro: чтения `a06a3c48,192`, `a0134d9c,76`, `a056b570,24`,
`a0569510,128`, `a01a8f30,48`; decompile `a0169a60`, `a01321c0`.

## Уточнение: общий menu dispatch установлен

Продолжение той же сессии установило условный UI-маршрут.
Menu record table начинается `a06a2b68` (`MENU_SETUP_START`),
**stride `0x64`**, в отличие от stride `0x80` строк значений.
Индекс 44 даёт USB record `a06a3c98`.

`MENU_SETUP_ADVANCED`, index 3, record `a06a2c94`:
список `+0x4c=a069fc6c`, count `+0x54=9`;
седьмое слово списка `a069fc84` равно 44.
Статическое членство USB в Advanced установлено, runtime-видимость нет.

Single-click handler `a0138f84` (имя из журнала) на L1
выбирает record из списка текущего слоя, проверяет список/count
и для типа record `+0x40==0` вызывает
`a01321c0(0x20,selected_record_index,0x66)`.
Ветка group `0x20 → a012e3fc` сохраняет index на `a012e518`
в `[a0fbc260]`. Для USB это 44.

На L2 индекс значения выводится из ID нажатого объекта:

```text
a013b520 sub r0,r11,0x234
a013b524 cmp r0,0x27
a013b528 bhi a013b67c
a013b530 bl  a01385a4
```

Для выбранной USB-записи dispatcher проверяет `index<3`,
ненулевой `[record+0x50]` и отличие от текущего GUI byte.
Затем:

```text
a01386f8 ldr  r2,[r3,0x50] ; a0fbc19e
a01386fc strb r6,[r2]      ; GUI index обновлён ДО wrapper
a0138700 ldr  r3,[r3,0x60] ; a0134d9c
a0138704 cmp  r3,0
a0138708 bne  a0138728
a0138728 mov  r0,r6        ; index из object_id - 0x234
a013872c blx  r3
```

Wrapper сохраняет index и передаёт `a0169a60`.
Setter сравнивает его с getter настроек, **не просто с уже обновлённым
GUI byte**. Выборы 0/1/2 соответствуют `led/storage/uart_car`.
Специальные исключения для Wi-Fi frequency/mode к USB record не относятся.

Внешний handler `a013d7d0` после своих guards передаёт событие
single-click (`param_3=0`); `a0138f84` также проверяет `a012fb64`.
Итого установлен условный путь
**touch event → Advanced record → USB L2 value → wrapper → settings setter**.
Получение физического touch, текущая видимость и фактическое переключение
не наблюдались. Ни один из трёх выборов не устанавливает selector 3.

Repro дополнения: xrefs `a0545d9c → a01385a4`;
disassemble `a01385a4`, callers `a01385a4 → a013b530`;
disassemble `a0138f84` offset 2000 limit 500;
decompile `a0138f84`, `a01321c0`, `a012e3fc`;
чтения `a06a3c98,100`, `a06a2c94,100`, `a069fc6c,36`.
Это снимает прежний статический пробел dispatcher/index в данной ветви,
но не закрывает всю UI state machine.

Координатор отдельно прочитал exact raw и подтвердил:
`a06a2b68+44*0x64=a06a3c98`, Advanced list pointer/count,
его седьмое слово 44, type USB record 0 и count 3,
`a0138700` загрузку `record+0x60`, передачу `r0=r6`,
`BLX r3`, relative target `a013b530 → a01385a4`.

```text
UI_MEMBERSHIP_PASS record=44 parent=Advanced slot=6 count=9
a013b520 8d0f4be2
a013b524 270050e3
a013b530 1bf4ffeb
a01386f8 502093e5
a01386fc 0060c2e5
a0138700 603093e5
a0138728 0600a0e1
a013872c 33ff2fe1
UI_DISPATCH_SELECTED_ASSERTIONS_PASS
```

Это выборочная сверка raw/table и целей, не выполнение UI.

## Каталог непрерывного именованного диапазона settings

Продолжение RTOS-сессии установило 46 последовательных именованных
записей `MENU_SETUP_*` с `a06a2b68`, stride `0x64`.
Последняя index 45 — `MENU_SETUP_SET_TUTORIAL`, адрес `a06a3cfc`;
range end inclusive `a06a3d5f`. Размер диапазона 4600 байт.
Координатор независимо прочитал raw offset `0x5a2b68`, подтвердил SHA-256
`a83863c31a6e6e6ca4ba738d3c993c7d3e643aaad1fd5e31ef6da14288e561e5`
и 256 нулевых байт после диапазона.

Сохранён полный [CSV этого диапазона](evidence/settings-menu-records-20261219.csv):
name, raw-поля `+40..+60`, списки дочерних индексов для проверенных групп.
`+58/+5c` не названы callbacks: среди них есть таблицы данных.
`+60` используется как callback в разобранных GUI-ветвях;
ненулевые значения всех 46 полей не доказывают их выполнение.

```text
SETTINGS_ROWS 46
TYPES {0:17,1:8,3:7,4:6,5:1,6:7}
GROUPS 7 MEMBERSHIP_ROWS 42 MEMBERSHIP_UNIQUE 42
NOT_IN_GROUP_LISTS [0,11,40,41]
CSV_BYTES 5637
CSV_SHA256 036a1c7d07240d439269394df16865c0bb1721e063af4c2a60ea8704c1e037c5
```

Членство type 6, проверенное Ghidra и повторно прочитанное из raw:

| Group index | Имя | Дети |
|---:|---|---|
| 0 | START | 4,1,2,8,15,16,17,18,24,25,35,20,26,3,28,30,13,19,29 |
| 1 | WIFI_L1 | 5,6,12,14 |
| 2 | SD_L1 | 7 |
| 3 | ADVANCED | 9,10,27,34,42,43,44,39,45 |
| 20 | VOICE_CONTROL_MAIN | 21,22,23 |
| 30 | CAMERA_RESET_L1 | 31,32,33 |
| 35 | BT_SETTINGS | 36,37,38 |

Отсутствие 0/11/40/41 в этих семи списках не доказывает недостижимость
через другие ссылки или runtime-конструирование.

**Граница полноты:** это весь непрерывный именованный raw-диапазон
по проверенному формату, не все возможные runtime menu nodes.
Универсальная декларация/cycle bound 46 не найдены.
`a01385a4` использует индивидуальный count record `+54`;
L1 читает count/list текущей группы, а L2 `cmp 0x27` ограничивает
ID смещение widget, не общий размер каталога. Значение `0x66`
из GUI-update также не объявляется count записей.
CSV сформирован однократным чтением raw, затем перечитан: 46 уникальных
индексов. Общая семантика всех settings setters этим не разобрана.
