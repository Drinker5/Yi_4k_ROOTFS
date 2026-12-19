# Библиотеки App boot: переданный каталог Ghidra

Источник — отчёт Ghidra MCP сессии `ses_d7224aad0ffeCw5V9iPDhu9cLF`,
переданный координатором; metadata соответствует exact marked RTOS
`38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`.
Независимый хеш локального raw проверен ранее
([границы](rtos-map-initial.md#независимая-read-only-сверка-локальных-файлов)).
Это транскрипция отчёта, не полный raw JSON и не независимая авторская
проверка. Камера не исследовалась.

## Поиск и вызов

`0xa029b1f8`: 54 пары, 53 `BL` и заключительный tail `B` по `0xa029b634`;
41 callback ненулевой и 13 нулевых. Таблица вызовов начинается с
`0xa029b20c`, затем шаг `0x14` до `0xa029b61c`; точные отдельные sites
ниже не приписываются выводу инструмента. Все переданные ненулевые ARM
function pointers чётны.

В начальных данных raw таблица `0xa06f2808` содержит 59 записей шага
`0x1c`: 40 из 41 ненулевого имени совпали, `libapplib.a` не найдено.
Наиболее похожее `libapp_connected_applib.a` по `0xa05ae23c` не равно
`libapplib.a`.

`0xa029b194 cmp r0,0 / bxeq lr` пропускает null callback. По
`0xa029b1c8 ldr r0,[r6,r4]`, `0xa029b1d0 BLX` вызывает Thumb
`0xa04f9744` для string `strcmp`; `0xa029b1d4 cmp 0`,
`0xa029b1d8` увеличивает индекс на шаг `0x1c`,
`0xa029b1dc bne 0xa029b1bc`, а `0xa029b1c0/c4` сравнивают индекс с
`0x3b` и выходят при равенстве. По `0xa029b1ec` аргумент —
`base + index*0x1c`, `0xa029b1f4 bx r3` вызывает исходный callback.

При ненайденном имени callback всё равно вызывается с индексом 59 и адресом
`0xa06f2e7c`; переданные байты там `0000000001000000`. Значение адреса и
последствия этого вызова не установлены; не делать вывод об эксплуатации,
успехе или отказе.

## Переданные 54 пары

| Имя | Callback |
|---|---|
| libapp.a | `0xa0100298` |
| libapplib.a | `0xa01c7c9c` |
| libaudio.a | `0xa024bb60` |
| libaudio_sys.a | `0xa0295b00` |
| libbsp.a | `0xa0297d98` |
| libcomsvc_fwupdate.a | `0xa0297dd0` |
| libcomsvc_misc.a | `0xa029bef0` |
| libcomsvc_shell.a | `0xa02a46c8` |
| libcomsvc_sys.a | `0xa02a81a4` |
| libcomsvc_test.a | `0` |
| libdsp_dspkernel.a | `0xa02e5c18` |
| libdsp_imgkernel.a | `0xa032dfa8` |
| libfs.a | `0xa0331194` |
| libfwprog.a | `0` |
| libimg_adj.a | `0xa0365fcc` |
| libimg_ae.a | `0xa0371de4` |
| libimg_awb.a | `0xa0375f58` |
| libimg_calib.a | `0xa037af54` |
| libimg_ituner.a | `0xa03a95c4` |
| libimg_proc.a | `0` |
| libimg_schdlr.a | `0xa03bc0d8` |
| libimg_utils.a | `0xa03bc110` |
| libkal.a | `0xa03bc804` |
| liblink.a | `0xa03d5000` |
| libmw_cfs.a | `0xa03e1a14` |
| libmw_dataflow.a | `0xa044c608` |
| libmw_dspflow.a | `0xa0473af8` |
| libmw_net.a | `0xa0479930` |
| libmw_unittest.a | `0` |
| libperipheral.a | `0xa0479968` |
| libprfile.a | `0` |
| libsoc.a | `0xa04979c0` |
| libsoc_bld.a | `0` |
| libsoc_bst_ddr3.a | `0` |
| libsoc_bst_lpddr2.a | `0` |
| libsoc_non_os.a | `0` |
| libsoc_test.a | `0xa04af89c` |
| libssp_unittest.a | `0` |
| libthreadx.a | `0` |
| libusb.a | `0xa04b231c` |
| libusb_mtp.a | `0xa04c47e0` |
| libusb_msc.a | `0xa04c00d8` |
| libusb_hid.a | `0xa04bc114` |
| libusb_cdcacm.a | `0xa04b29c8` |
| libusb_simple.a | `0xa04c7de8` |
| libusb_stream.a | `0xa04c81ac` |
| libusb_dfu.a | `0xa04b2a00` |
| libusb_uvc.a | `0xa04c9dd4` |
| libusb_driver.a | `0xa04bba48` |
| libusb_hostclasses.a | `0xa04bc508` |
| libusb_hostcontroller.a | `0xa04bc540` |
| libusb_pictbridge.a | `0xa04c7ab8` |
| libamboot_bld.a | `0` |
| libfoss.a | `0` |

Наличие пары и условного вызова не доказывает успешной инициализации,
реального выполнения callback, запуска Linux или USB. Семантика указателей,
кроме отдельно рассмотренных ниже, не проанализирована.

## Уточнение семантики: UVC — build metadata

Переданное продолжение Ghidra-разбора той же сессии исправляет возможную
трактовку каталога как списка функций init или регистрации API. Для UVC
callback `0xa04c9dd4` заполняет **build-metadata record**; первые 56 байт
callback stream `0xa04c81ac` идентичны. Это не доказательство одинаковой
семантики всех остальных указателей.

UVC — индекс 51: `0xa06f2d9c = 0xa06f2808 + 51*0x1c`,
первое слово `0xa05ae134`. По raw A32 `0xa04c9dd4`
(`FUNCTION_NOT_FOUND` для функции): `movw r12,0xd0a4`,
`movw r1,0x6c90`, `movw r2,0x7a70`, `mov r3,0`,
`movt r12,0xa05e`, `movt r1,0xa05a`, `movt r2,0xa063`;
`0xa04c9df0` записывает `r12 → [r0+4]`, `0xa04c9df4`
`r1 → +8`, `0xa04c9df8` `r2 → +0x18`, далее
`0xa04c9dfc`, `0xa04c9e00`, `0xa04c9e04` записывают ноль в
`+0xc`, `+0x10`, `+0x14`; `0xa04c9e08 bx lr`.
`+4=0xa05ed0a4` указывает на встроенную строку build/compiler;
`+8=0xa05a6c90` указывает на четыре нулевых байта, их смысл неизвестен;
`+0x18=0xa0637a70` указывает на `ab7a852`. Поле имени `+0`
не меняется. Функциональный указатель UVC в этом фрагменте не записан.
Назначение полей как build metadata — интерпретация, не формально
подтверждённое описание структуры.

Отдельные UVC-якоря по строкам: `0xa063efe4` initialize →
`FUN_a04c9270`; `0xa063ead0` control_request → xref `0xa04c8840` в
`FUN_a04c874c`; `0xa063f13c` payload send → xrefs `0xa04c94d0/95f0`
в `FUN_a04c9488`; `0xa063efc8` entry → xref `0xa04c91e4` вне
определённой функции. Связь этих якорей с записью metadata не доказана.

Переданные запросы для уточнения: read_memory `0xa06f2d9c,28`,
`0xa04c9dd4,80`, `0xa04c81ac,80`, `0xa05ed0a4,80`, `0xa05a6c90,80`,
`0xa0637a70,80`; disassemble `0xa029b1f8` offset 230 limit 20,
`0xa029b194`; xrefs к указанным строкам. Следующий отдельный этап —
реальная регистрация UVC class; этот каталог её не доказывает.

## Переданные запросы

`get_program_info`, `list_segments`; disassemble `0xa029b1f8` offsets
0/100/200 limit 100, `0xa029b194`, `0xa04f9744` offset 35 limit 25;
read_memory `0xa06f2808,1652`, `0xa06f2e7c,8`, `0xa05ade5c,856`,
`0xa0552460` и `0xa05ae23c,120`. Неприведённая длина для `0xa0552460`
не уточнена в переданном отчёте; повторять запрос следует с явно выбранной
границей.
