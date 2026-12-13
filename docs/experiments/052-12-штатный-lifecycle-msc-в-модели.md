## 12. Штатный lifecycle MSC в модели

На базе `a87335cab6ae46cabd32f31dcbebb92a6c32b45c` verifier независимо
запустил временный `stock_lifecycle.py` в Python 3.12.10 / Unicorn 2.1.4:
1/1 OK. Оба тестовых модуля совпадают с HEAD; стенд сверил обе версии RTOS
и Linux. CONNECT регистрирует MSC; штатный `CONFIGURE→USB_APP_START/
REC_CONNECTED_CAM` не регистрирует его повторно. `REMOVE→USB_REMOVED→SHUTDOWN`
достигает подготовки Poweroff, вызывает `ClassUnHook` и снимает бит. Буфер
нулевой; отдельного release в наблюдаемой очереди нет. I/O, SD и IRQ модельны;
`No Media` оставляет MSC зарегистрированным ([границы](../usb-media-linux.md)).
Teardown карты/UDC/IRQ/PHY не доказан, другой штатный отложенный producer
остаётся открытым. Это не подтверждение передачи USB или аппаратный допуск.

**Windows, 2026-12-13 (+05:00), только чтение:** PnP показал camera USB/Files
disk present в 23:48:17.678 и оба absent в 23:48:36.148; перехода
absent→present не наблюдали, нажатие наблюдатель не проверял. `Get-WinEvent`
за 23:47:45–23:49:10: System 1, Partition/Diagnostic 2,
Storage-ClassPnP/Operational 505, совпадений по камере 0; Kernel-PnP
Configuration 0, DriverFrameworks channel disabled. Исчезновение PnP видно,
ejection/flush журналами не подтверждены; карта, RTOS release, UDC/IRQ/PHY
неизвестны. Устройство, настройки и прошивка не менялись.

**Статический разбор RTOS, без запуска; SHA образа совпал.** `SHUTDOWN_USB_RM`
предшествует очереди shutdown; `Usb MSC Stop` — `ClassUnHook`; входной лог:
`ClassUnHook() called`. `Class de-init` следует за снятием регистрационного
бита, но не подтверждает release UDC/IRQ/PHY или карты. `Class release fail`
есть, однако диспетчер класса не передаёт ошибку backend; `DeviceSystemRelease`
идёт до освобождения буфера. Logger пишет в RAM, штатный доступ к нему не
подтверждён. См. [USB handoff](../usb-handoff.md).

**Офлайн cold-prefix:** Unicorn исполнил префикс после reset/BSS и штатно
остановился на ожидании второго ядра (`0xa04a1d78`); fixture core 1 не
исполняет, ответ не подменялся. До остановки ARM не дошёл до чтения VBUS,
USB queues, SD или меню. Код 0 отмечает только эту остановку, не отсутствие
захвата MSC при полном старте. Статика назначает RTOS logger на UART0;
`RtosActive.log` — условный канал. Практическая доступность обоих не подтверждена.

**Изолированная `dualcore.py`:** код 1. Два Cortex-A9 с общей RAM записали
`1` и `2` в `0xa078c140`; core0 — post-reset, core1 вошёл с `0xa01000fc`,
MPIDR моделируется. Остановка `0xa04a1eb4–bc` при пассивном MMIO
`0xf000277c`; второй обмен, SD/меню/USB не достигнуты, обычный boot не
подтверждён. PLL и UART — заглушки.

Два повтора `dualcore.py` завершились кодом 1 на `0xa04a1ebc`; `SCTLR.M=0`.
Альтернативный расчёт ARM section `[0xa0b9fc00]=0xf0000c12` даёт identity
для обоих адресов. RTOS записывает `0xffff` в `0xf000277c`, ждёт `0`, затем
пишет `1` в `0xf0002730`. Физический блок SoC и семантика регистра неизвестны:
это нельзя называть таймером или использовать для задания тика. Публичный A9
DTS не устанавливает карту YI A9SE.

