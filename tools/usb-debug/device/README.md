# USB Debug YI 4K: сторона камеры и ARM-стенд

Цель — обычная YI 4K `Z16V13L`, база psolyca `v1.10.52`, ядро `3.10.71`.
Формат обмена — [YID1](../protocol.md). В комплекте **нет аппаратного
USB-кандидата**: сборка для камеры только проверяет маркер и отказывает до любых
операций с USB, а отдельная тестовая сборка работает с Linux PTY.

## Почему аппаратный запуск заблокирован

`/proc/ambarella/usbphy0` показывает роль PHY (`host`/`device`), а не владение
Linux/RTOS. Files может работать в RTOS без Linux-модуля и без экземпляра в
`/sys/class/udc`. Наличие пустого sysfs, отсутствие `g_ether` и отсутствие
подключённого кабеля не дают разрешения на захват. Более того, загрузка
`ambarella_udc.ko` уже сбрасывает контроллер и передаёт IRQ Linux до регистрации
UDC; выгрузка не возвращает подтверждённое владение RTOS. Проверяемого
пользовательского handoff с гарантией возврата пока нет.

`yi-usb-debug-camera-blocked` не принимает аргументы, не линкует тестовый
транспорт и не запускает процессы. Он читает только метаданные пустого обычного
файла `/tmp/yi-usb-debug.enable` (только если `/tmp` — tmpfs, ссылки не
принимаются). Без маркера завершается с `0`, с корректным маркером —
`12 / owner_unknown`. Не открывает `ttyGS0`, не загружает/удаляет модули, не
меняет PHY, ничего не пишет в состояние камеры. Штатная загрузка не изменена;
скрипта для `bootcmd.sh`, SD-поставки и ожидания ПК нет. Не копировать эти
бинарники на карту.

## Сборка и проверка (WSL Linux)

Требуются Zig **0.13.0**, `qemu-arm-static`, Python 3 и GNU `readelf`.
`base` — распакованный исходный rootfs `v1.10.52`, например результат
[базовой сборки](../../../docs/build.md). Из корня репозитория:

```sh
src=tools/usb-debug/device
out=$(mktemp -d "$HOME/yi-debug-arm.XXXXXX")
base="$HOME/yi-build-stage2/base-tree"
# Задавайте абсолютные пути в ZIG и QEMU, если инструменты не в PATH.
export ZIG=${ZIG:-zig}
qemu=${QEMU:-qemu-arm-static}
sh "$src/build.sh" "$out"
python3 "$src/test-pty.py" --qemu "$qemu" --rootfs "$base" --out "$out"
sha256sum "$out"/yi-usb-debug-*
```

Для GCC-кросскомпилятора проект не требует sysroot заголовков и libc:
обе поставляемые стенду сборки — статические `arm-linux.3.10-musleabihf` /
Cortex-A9.
Тест проверяет ARM EABI5 hard-float, отсутствие `PT_INTERP` и `DT_NEEDED`
(библиотеки rootfs не требуются), а отдельно запускает штатный ARM BusyBox
с загрузчиком `/lib/ld-linux-armhf.so.3` и библиотекой `libc.so.6` из базового
rootfs через QEMU `-L`. Это проверка зависимостей пользовательских ELF,
не симуляция устройства. QEMU `-r 3.10.71` подменяет строку релиза для `uname`,
не исполняет ядро камеры и не подтверждает совместимость системных вызовов
с реальным Linux 3.10.

Контрольный прогон в WSL2 с Zig 0.13.0 и QEMU 6.2.0: **8 тестов прошли**.
Оба ELF из двух отдельных каталогов сборки совпали побайтово (`cmp`):

| ELF | Размер, байт | SHA-256 |
|---|---:|---|
| `yi-usb-debug-camera-blocked` | 20 632 | `c4ce5a46ec722bf815aae580cfca92a366eb20cf1b717361ba1b687b86a57320` |
| `yi-usb-debug-pty` | 44 148 | `f0550d8372c163fee5eeedb9054aff81aa720a380e46417b7c2233f3c0d5b3f8` |

### Сквозной тест с адаптером Windows ↔ WSL

Создать приватную фикстуру на tmpfs:

```sh
fixture=$(mktemp -d /dev/shm/yi-debug.XXXXXX)
mkdir "$fixture/proc"
touch "$fixture/enable" "$fixture/proc/modules"
```

Аргументы процесса, который запускает WSL-адаптер после выделения PTY:

```sh
"$qemu" -cpu cortex-a9 -r 3.10.71 -L "$base" \
  "$out/yi-usb-debug-pty" "$fixture" '{tty}'
```

Адаптер передаёт PTY master на stdio Windows и заменяет `{tty}` на абсолютный
путь вроде `/dev/pts/7`. Responder принимает только такой тип пути и печатает
`yi-usb-debug: ready` в stderr после настройки порта. Строки YID1 идут только
через PTY. Из корня репозитория в PowerShell 7 укажите Linux-пути, которые
получились на предыдущих шагах:

```powershell
$qemu = '/путь/к/qemu-arm-static'
$base = '/путь/к/распакованному/rootfs'
$device = '/путь/к/сборке/yi-usb-debug-pty'
$fixture = '/dev/shm/yi-debug.XXXXXX' # Фактический результат mktemp.
$log = Join-Path $env:TEMP ('yid-arm-' + [guid]::NewGuid().ToString('N') + '.jsonl')
.\tools\usb-debug\test-interop.ps1 -DeviceCommand @(
    $qemu, '-cpu', 'cortex-a9', '-r', '3.10.71', '-L', $base, $device, $fixture, '{tty}'
) -OutputPath $log
```

Сквозной прогон дал `pong → kernel=3.10.71;modules=g_serial → stopping`;
три ID совпали, responder завершился с кодом `0`. Модуль в ответе имитирован.

Вариант без аргумента `{tty}` берёт ссылку
`$fixture/dev/ttyGS0` на slave; для проверки переподключения harness закрывает
первый master и заменяет эту ссылку вторым PTY. Вариант с фиксированным slave
при потере соединения завершается, чтобы не открыть впоследствии чужой PTY
с повторно использованным номером.

### Проверяемое поведение

Стенд запускает только процесс Debug. Блокировка на каталоге tmpfs исключает
одновременный запуск; `owned-serial` моделирует только собственный ресурс.
Неудачный старт без tty ограничен примерно одной секундой, после чего
responder удаляет свой ресурс. В режиме с заменяемым PTY отстыковка очищает
парсер и ждёт нового пути вне загрузки камеры. `stop` передаёт `stopping`
и завершает только Debug после успешной записи ответа в tty. Тайм-аут записи
не считается подтверждённым `stop`; при заменяемом PTY можно переподключиться
и повторить команду. Выгрузка физического gadget сразу после записи ответа
не реализована и требует отдельной проверки фактической доставки на ПК.

| Сценарий | Код / событие |
|---|---|
| Нет маркера / маркер непустой или ссылка | `0` / `10 bad-marker` |
| Повторный запуск во время сеанса | `11 already-running`; действующий сеанс продолжается |
| Нет источника сведений о модулях | `12 modules-unavailable`; на камере с маркером — `12 owner_unknown` |
| Files (`files-active`, `g_mass_storage` или `g_acm_ms`) / `g_ether` | `13 files-active` / `14 g_ether-active` |
| Занятый UDC (`udc-busy`, сторонний `g_*` или уже существующий `owned-serial`) | `15 udc-busy`; чужой ресурс не удалён |
| Инъекция отказа `module-fail` / отсутствует `ttyGS0` | `16 module-failed` / `17 ttyGS0-unavailable`; ресурса Debug не осталось |
| `ping → status → stop`, затем повторный запуск | `pong → kernel=…;modules=… → stopping`; `0 stopped` |
| Обрыв, замена PTY, `ping → stop` | `disconnected → ready → pong → stopping`; `0 stopped` |
| `SIGTERM` процессу Debug | `0 interrupted`; ресурс освобождён |
| Подмена ресурса фикстуры перед `stop` | `18 module-release-failed`; подменённый объект не удалён |

Тесты также проверяют `usb` без поля `kernel`, `unknown-command` с исходным
ID, ограничения формата, пропуск недоступных/некорректных полей PHY/UDC и
отмену старого `stop` без завершающего `LF` префиксом `CAN LF` следующего
запроса. PHY, UDC и операции с модулями в этих тестах **имитированы**; ни
физическое USB-подключение, ни Windows CDC ACM, ни возврат Files не проверены.
