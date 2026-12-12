# 18. Перезагрузка YI 4K с ПК по USB — 2026-12-12

**Результат:** в проверенных интерфейсах `v1.10.52` штатную команду полной
перезагрузки не нашли. Есть обработчик сброса в Linux и отдельная процедура
RTOS. Пока не подтверждены вызов этой процедуры по USB, сохранность данных
при сбросе и признак нового запуска обеих ОС. Аппаратной пробы не было.

## Что проверили без камеры

База проекта `66f8b83`, образ psolyca из [описания оборудования](hardware.md).
Смещения ниже — в распакованных разделах; адреса ARM указаны с базой.

**RNDIS, TCP 7878.** В `cmdYi` (`142dd86`) и `Yi4kAPI` (`62b999b`) есть
`auto_power_off`, это настройка таймера. В `_part_lrtos.a9s` (SHA-256
`c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141`)
есть строка `dev_reboot` на `0x450504`. Проверка диспетчера `set_setting`
показала, почему одной строки недостаточно:

- `0xa01649d8` получает от `0xa016326c` число записей **96**.
  Цикл `0xa0164a60…0xa0164a90` сравнивает имя с полем `+8` таблицы
  `0xa06a5fa4`, шаг 100. На совпадении `0xa0164aac…0xa0164ad0` проверяет
  и вызывает указатель `+96`. При отсутствии имени возвращается ошибка
  для `msg_id=2` (`0xa0164afc`).
- Между `led_mode` и `meter_mode` нет записи `dev_reboot`, в остальных
  строках таблицы её тоже нет. Это вывод о данном диспетчере, а не обо всех
  возможных командах RTOS. `AMSG_NETCTRL_CUSTOM_REBOOT_WIFI` относится к сети;
  `netctrl_burnin_fw` связан с обновлением прошивки. Оба исключены из пробы.

Проверка из каталога распакованных разделов, Python 3:

```python
from pathlib import Path
import struct

rt = Path("_part_lrtos.a9s").read_bytes()
rows = [struct.unpack_from("<8x64s24xI", rt, 0x5a5fa4 + 100*i) for i in range(96)]
names = [name.split(b"\0", 1)[0].decode("ascii") for name, setter in rows]
led = names.index("led_mode")
print(hex(rt.index(b"dev_reboot\0")), names[led:led+2], "dev_reboot" in names)
```

**Files.** Наблюдается USB Mass Storage `XiaoYi SportCamera 2`. Извлечение
и возврат носителя через `IOCTL_STORAGE_LOAD_MEDIA2` восстанавливают том,
но не дают свидетельства новой загрузки. На этом подключении RNDIS отсутствует.
Команду перезапуска камеры через Files не подтвердили.

**RTOS.** Строка `Usage: reboot [yes]` (`0x4b0424`) относится к обработчику
RTOS `0xa02a3fe0`. Это не команда TCP API. Из `0xa02a401c` есть вызов
`0xa0222ed4`: сначала `0xa0222e20` обходит слоты и при выполнении условий
вызывает `0xa03d8ef8` для букв A–C (диагностика `AmpCFS_Sync` на `0x496310`,
`AmbaFS_Sync` на `0x5119f0`), затем вызывается `0xa02969bc`. Ошибка
синхронизации не обязательно прерывает последовательность. В списке событий
штатного `SendToRTOS` команды reboot нет.

**Linux.** В `_part_lnx.a9s` (SHA-256
`d2a56ebe33f42866466b37b4a8ac29cf79a5c60c035ea776c431567ddeec1f7f`)
дескриптор `Ambarella S2E` на `0x53c54c` ссылается из `0x53c594` на
`0x4001d894`. Код соответствует
[ambarella_restart_machine](https://github.com/sin5678/DJI_Ambarella_Linux/blob/e27b678e50fcd5836c072365815288ae03e4d6e1/arch/arm/mach-ambarella/ambalink/init.c#L429):
отключение прерываний, очистка кеша, последовательность сброса контроллера.
Это аргумент в пользу системного сброса, но поведение RTOS и возврат USB
после него на `Z16V13L` не проверены.

В rootfs `/sbin/reboot` — ссылка на BusyBox. В `inittab` есть `umount -a -r`,
но цикл остановки служб в `rcK` закомментирован. В штатном `ambafs.ko`
(SHA-256 `ddfe30eac9d5c5e4fcbbc6e56cbce4ebe5bb252f53b02638021b629fe589fb7d`)
`ambafs_file_fsync` состоит из `mov r0, #0; bx lr`, `ambafs_umount` вызывает
`generic_shutdown_super` и `kfree`. Успех `fsync` со стороны Linux не
подтверждает сброс кеша карты в RTOS. Поэтому Linux `reboot` не выбран.

Воспроизведение статической проверки в WSL с ARM binutils:

```sh
obj=arm-linux-gnueabi-objdump
rt() {
    "$obj" -D -b binary -m arm --adjust-vma=0xa0100000 \
        --start-address="$1" --stop-address="$2" _part_lrtos.a9s
}
rt 0xa016326c 0xa0163274
rt 0xa01649d8 0xa0164bb0
rt 0xa02a3fe0 0xa02a403c
rt 0xa0222e20 0xa0222ee8
rt 0xa03d8ef8 0xa03d8ff4
"$obj" -D -b binary -m arm --adjust-vma=0x40008000 \
    --start-address=0x4001d894 --stop-address=0x4001d8e0 _part_lnx.a9s
"$obj" -dr ../base-tree/lib/modules/3.10.71/kernel/arch/arm/mach-ambarella/ambalink/ambafs/ambafs.ko |
    grep -A8 -E '<ambafs_(file_fsync|umount)>:'
```

## Исходное состояние рабочей карты

`check-camera.ps1`: `USB direct route: False`, Live TCP не обнаружен.
Интернет через `Ethernet 5`, шлюз `192.168.0.1`. Files: `H:`, exFAT Healthy.
С карты только читали. На ПК сохранён снимок
`E:\Devices\yi-camera\microsd-files-reboot-66f8b83`, SHA-256 `manifest.json`
`a3c2679c5ab4d560f641a83b263f1d0fdf5d7e41fdbdb348123269207c282ad5`.
При создании и отдельной проверке совпали 5 файлов и 4 каталога. От снимка
перед 16б отличаются только `rtmp.log` и `rtmp_live_0.log`.

Для нового снимка в Files (Windows, Python 3.12+, PowerShell 7):

```powershell
$h = 'tools/usb-debug/host'
py -3 -B "$h/test-files-snapshot.py" -v
py -3 -B "$h/files_snapshot.py" --backup "$private\new-snapshot"
py -3 -B "$h/files_snapshot.py" --verify "$private\new-snapshot"
```

`$private` — существующий закрытый каталог на локальном диске ПК вне Git.
Скрипт рассчитан на размеры диска и тома текущей карты. Новый каталог снимка
должен отсутствовать. Манифест создаётся только при совпадении копии с двумя
чтениями карты. Сверка строгая, включая скрытые пути, пустые каталоги и журналы.
Сохранить хеш манифеста отдельно и сравнить при `--verify`. Это сверка файлов,
не доказательство отсутствия открытых дескрипторов или завершения записи RTOS.

5/5 тестов прошли: резервирование и защита от перезаписи, отказ при наличии
автозапуска/обновления/комплекта, изменение данных при копировании, смена тома,
добавление файла после снимка. Отдельно проверен отказ для назначения на `H:`.

## Следующий шаг

Искать штатный путь запроса **со стороны RTOS** с завершением файловых операций
и независимым признаком её старта. Для Linux учесть гибернацию: смена адреса,
повторная аренда DHCP и новый SSH-сеанс не доказывают перезагрузку. Для
проверки `boot_id` сначала установить его поведение при восстановлении из
гибернации. До появления достоверных признаков двух запусков не считать
возврат USB успехом. Перед пробой — стенд отказов, [независимый допуск](testing.md)
и свежая сверка карты. Допуск 16б исчерпан.
