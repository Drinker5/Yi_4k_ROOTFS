# USB и ядро YI 4K `Z16V13L`

Цель — обычная YI 4K (`YAS.1616.INT`, не 4K+) и [psolyca `v1.10.52`](https://github.com/psolyca/Yi_4k_ROOTFS/releases/tag/v1.10.52) (`6a6e87526f3985ec8bfddb4e7b0074d51f9d3b52`). Ниже — проверка файлов и исходников, **не новая проба на камере**.

**Краткие тематические страницы:** [аппаратура и наблюдения](hardware/platform.md) ·
[ядро и USB](hardware/kernel-usb.md) · [передача USB и Files](hardware/usb-handoff.md) ·
[подготовка и возврат](hardware/recovery.md).
Ниже сохранён исторический материал, включая прежние предложения проб;
действующий аппаратный STOP и статус — в [current-state.md](current-state.md).

**Вывод.** Следующую пробу UVC можно спроектировать без замены ядра; готового допущенного кандидата пока нет. Штатный Linux не предоставляет готовую Webcam-функцию, но допускает внешние модули, а его UDC имеет bulk IN. Отдельная перспективная ветка — **встроенный UVC в RTOS**: в обоих образах найдены обработчик режима и шаблоны bulk-UVC. Его переключатель может сохранять настройки; запускать его с карты в расчёте на откат одним извлечением карты нельзя. Для Linux-пробы ещё нужно подобрать и проверить ABI сборки, затем на устройстве доказать bind, энумерацию и передачу кадров. Для UAC на неизменном UDC нет подтверждённого изохронного канала; не включать звук в первый кандидат.

## Подтверждено по файлам: ядро, конфигурация и ABI

- Сравнили локальные `YI-4K-Z16-v1.10.52-psolyca.bin` (SHA-256 `d24ce6c53fa2811fe42a11290c23cffbf8f3a1e9b66789a3a04d30db19549c5b`) и `YI-4K-Z16-v1.10.9-official.bin` (MD5 `206cbfb0acd186b6579851e5905ad6fa`, по локальному журналу и каталогу YI). `_part_lnx.a9s` (SHA-256 `d2a56ebe33f42866466b37b4a8ac29cf79a5c60c035ea776c431567ddeec1f7f`) и `_part_fdt.a9s` совпадают побайтово; `_part_lrtos.a9s` и rootfs различаются. `ambarella_udc`, `udc-core`, `libcomposite`, `g_mass_storage` совпадают по байтам в обоих rootfs и в теге; `g_ether` есть только в psolyca ([добавление](https://github.com/psolyca/Yi_4k_ROOTFS/commit/2c3e3b769080ef9ab873b35ba948f84d740da1fb)). SHA-256 исходного UDC: `52fa226e897cbe7e454116220558841cb719215d936c9154ab3c35c27e629608`.
- Баннер из Linux-раздела: `Linux version 3.10.71 (jenkins@360ants) ... #1 PREEMPT Fri Jun 22 05:12:12 CST 2018`. DTB: `model = "Ambarella A9S EVK Cheetah"`, `compatible = "ambarella,s2e"`, `cpu@0` — `arm,cortex-a9`; `udc@60006000` — `ambarella,udc`, PHY `amb,usbphy` указывает на `usbphy@70170050`. Это имена платы/SoC **в образе**, не проверка идентификаторов с запущенного экземпляра.
- Извлечённый IKCONFIG (SHA-256 `d8c73bf01d5dc96ad676338f9a529ec59a31687e40ee957382c1b60fe6bb629a`): `CONFIG_CPU_V7=y`, `CONFIG_AEABI=y`, `CONFIG_PLAT_AMBARELLA_S2E=y`, `CONFIG_PLAT_AMBARELLA_BOSS=y`, `CONFIG_PREEMPT=y`, нет SMP; `CONFIG_MODULES=y`, `CONFIG_MODULE_UNLOAD=y`, отключены `MODVERSIONS`, `MODULE_SIG`, `MODULE_FORCE_LOAD`. USB: `CONFIG_USB_AMBARELLA_PHY=y`, `CONFIG_USB_GADGET=m`, `CONFIG_USB_AMBARELLA=m`, `CONFIG_USB_LIBCOMPOSITE=m`, `CONFIG_CONFIGFS_FS=y`, `CONFIG_USB_MASS_STORAGE=m`; `CONFIG_USB_ETH` выключен **в конфиге ядра**, но rootfs psolyca поставляет внешнее `g_ether.ko`. `CONFIG_MEDIA_SUPPORT` и `CONFIG_SOUND` выключены, нет модулей V4L2/videobuf2, ALSA, `g_webcam`, `usb_f_uvc`, `g_audio`/UAC. GadgetFS и FunctionFS выключены, поэтому скрипт userspace не получает такой интерфейс из коробки. `nm -u libcomposite.ko` показывает `configfs_register_subsystem`, а `strings` — `usb_gadget`; это наличие основы gadget configfs, а не функции `uvc`/`uac` в ней. `CONFIG_IKCONFIG_PROC=y` позволяет отдельно сверить `/proc/config.gz` на камере.
- Модули — ELF32 little-endian ARM EABI5 (ARMv7-A). Точный `vermagic`: `3.10.71 preempt mod_unload ARMv7` (в `.modinfo` есть завершающий пробел). `g_ether`, `g_mass_storage` и `g_acm_ms` зависят от `libcomposite`; `libcomposite` и `ambarella_udc` — от `udc-core,usb-common`; `udc-core` — от `usb-common`. `g_ether` использует UDC через общую подсистему, а не прямой зависимостью от конкретного `ambarella_udc`. `nm -u ambarella_udc.ko` показывает vendor-импорты `boss_*` и `ambarella_virt_to_phys`; отсутствие CRC модверсий не делает одинаковую строку `vermagic` доказательством совпадения layouts и экспортов.

Воспроизведение на ПК, не на устройстве (WSL; `$work` и `$dev` — абсолютные пути к каталогу для временных файлов и каталогу двух сохранённых образов):

```bash
mkdir -p "$work"; cd "$work"
curl -fsSLo unpack.py https://raw.githubusercontent.com/psolyca/Xiaomi_Yi_4k_Camera/e47664877c910b7b4039f4f425ae09397b3a3e4d/firmware_unpacker/amba_fwpak_yi.py
python3 unpack.py -x -f "$dev/YI-4K-Z16-v1.10.52-psolyca.bin" -d "$work/rel"
python3 unpack.py -x -f "$dev/YI-4K-Z16-v1.10.9-official.bin" -d "$work/stock"
for p in lnx fdt lrtos rfs; do sha256sum {rel,stock}/_part_$p.a9s; done
cmp rel/_part_lnx.a9s stock/_part_lnx.a9s; cmp rel/_part_fdt.a9s stock/_part_fdt.a9s
strings rel/_part_lnx.a9s | grep 'Linux version 3\.10\.71'
dtc -q -I dtb -O dts rel/_part_fdt.a9s > rel.dts
python3 - <<'PY' > rel.config
import gzip, pathlib, sys
b = pathlib.Path('rel/_part_lnx.a9s').read_bytes()
p = b.index(b'IKCFG_ST') + 8
sys.stdout.buffer.write(gzip.decompress(b[p:b.index(b'IKCFG_ED', p)]))
PY
sha256sum rel.config
m=lib/modules/3.10.71/kernel/drivers/usb/gadget
for n in ambarella_udc udc-core libcomposite g_mass_storage g_ether; do
  unsquashfs -cat rel/_part_rfs.a9s "$m/$n.ko" > "$n.ko"
  modinfo "./$n.ko" | grep -E '^vermagic:|^depends:'
done
sha256sum ./*.ko
readelf -hA ambarella_udc.ko; readelf -p .comment g_ether.ko
readelf --debug-dump=info g_ether.ko | grep -m4 -E 'DW_AT_(producer|comp_dir)'
nm -u ambarella_udc.ko libcomposite.ko g_ether.ko
```

Распаковщик сообщил `Detection finished with unusual condition, verify files` у обоих образов; для выводов выше проверялись сами разделы, декомпрессия IKCONFIG и содержимое SquashFS, а не только код возврата.

## Доступные исходники и инструментарий

| Источник | Что можно использовать / чего не доказывает |
|---|---|
| [psolyca rootfs](https://github.com/psolyca/Yi_4k_ROOTFS/tree/v1.10.52), `git ls-tree -r --name-only v1.10.52` | Образы, скрипты, бинарные модули. Точные исходники kernel/UDC, дерево заголовков и `Module.symvers` в теге не найдены. Строка из UDC называет `SportCam-z16-release/ambalink_sdk_3_10/linux/drivers/usb/gadget/ambarella_udc.c`. |
| [DJI/Ambarella `e27b678e`](https://github.com/sin5678/DJI_Ambarella_Linux/tree/e27b678e50fcd5836c072365815288ae03e4d6e1) | Родственное vendor-дерево **3.10.71**, `arch/arm/configs/ambarella_a9s_ambalink_boss_squashfs_defconfig`, драйвер `ambarella_udc.c`, `epautoconf.c`, UVC/UAC. Не Z16 build: например, драйвер датирован `12 August 2015`, бинарный YI — `2 August 2011`, таблицы имён endpoint различаются. Полезно для проверки vendor ABI, но не брать готовые `.ko` без сверки. |
| [Linux stable `v3.10.71`](https://kernel.googlesource.com/pub/scm/linux/kernel/git/stable/linux-stable/+/refs/tags/v3.10.71/drivers/usb/gadget/) | База API и сравнение `g_ether` (DWARF: `/home/dev/kernel/v3.10.y`), не исходники ядра YI. `g_webcam` требует `VIDEO_DEV` и `VIDEOBUF2_VMALLOC`, `g_audio` — `SND`/`SND_PCM` (см. `Kconfig`). Их нельзя просто взять и загрузить на неизменном наборе зависимостей. |
| [hello/kasa](https://github.com/hello/kasa/tree/762398dc7ceff508a4ac834ff93b14955d802328/ambarella/kernel/linux-3.10), [OpenIPC `ambarella-s3l`](https://github.com/OpenIPC/linux/tree/7022a237c60bc65ffbd4fd0715671e70a49c7a6b) | В обоих `Makefile` — **3.10.104**. Справочный код, не подтверждённый Z16 SDK и не замена заголовков YI. |

Баннер ядра и `.comment` модуля `g_ether` независимо указывают `Linaro GCC 4.9-2014.09` / `4.9.2 20140904 (prerelease)`. DWARF модуля: `-marm -march=armv7-a -mabi=aapcs-linux -mfloat-abi=soft -mtune=cortex-a9`. Это флаги ядра, а не ABI пользовательских программ (в rootfs есть `ld-linux-armhf.so.3`). В Ubuntu 22.04 `apt-cache policy gcc-arm-linux-gnueabi gcc-arm-linux-gnueabihf` предлагает GCC 11, не точный Linaro. ARM binutils были скачаны и использованы без установки в систему (`apt-get download binutils-arm-linux-gnueabi=2.38-3ubuntu1 libbinutils:amd64=2.38-3ubuntu1`, `dpkg-deb -x`; нужен `LD_LIBRARY_PATH` на извлечённые библиотеки), но точный GCC и полное Z16-дерево не получены. [Архив Linaro](https://releases.linaro.org/archive/14.09/components/toolchain/binaries/) в этой проверке не открылся по TLS, это не доказательство недоступности вообще. Перед выпуском `.ko`: точный `rel.config`, Kbuild с `ARCH=arm`, сверка DWARF/layouts `usb_gadget`, `usb_ep`, `usb_request`, `usb_function`, `usb_composite_driver` и `struct module`, кандидатных импортов с реальными экспортами (`readelf`, `nm`, `modules.symbols`, подготовленный `Module.symvers`/список экспортов ядра). Не подменять release-строку или проверку совместимости, не использовать force-load. Совместимый компилятор и заголовки отдельно должны пройти стендовую проверку.

## Endpoints: двоичный драйвер YI и выводы из исходников

Контрольные размеры структур **из DWARF поставляемого `g_ether.ko`** (`readelf --debug-dump=info`, поле `DW_AT_byte_size` у `DW_TAG_structure_type`), байт:

| `module` | `usb_request` | `usb_ep` | `usb_gadget` | `usb_gadget_driver` | `usb_function` | `usb_configuration` | `usb_composite_dev` | `usb_composite_driver` |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 336 | 52 | 36 | 280 | 92 | 88 | 116 | 68 | 132 |

У `ambarella_udc`, `libcomposite` и `g_mass_storage` секция `.debug_info` отсутствует. Размеры дают быструю проверку сборочных заголовков; одинаковый размер не исключает разных смещений полей или других расхождений ABI.

**Стендовая проверка заголовков.** Из дерева DJI `e27b678e` с входным IKCONFIG от YI собран `drivers/usb/gadget/ether.o` с DWARF. Использован [kernel.org GCC 4.9.4 nolibc](https://mirrors.edge.kernel.org/pub/tools/crosstool/files/bin/x86_64/4.9.4/x86_64-gcc-4.9.4-nolibc-arm-linux-gnueabi.tar.xz) (SHA‑256 архива `df4bbafb808f6d55dbcb983904193a54a90825153a355e74717fff9a30161630` по `sha256sums.asc`), не оригинальный Linaro. На Ubuntu 22.04 для `cc1` понадобилась `libmpfr.so.4` (распакован Debian `libmpfr4_3.1.5-1_amd64.deb`, путь `usr/lib/x86_64-linux-gnu` включён в `LD_LIBRARY_PATH`); `HOSTCFLAGS=-fcommon` нужен для старого `dtc`. Команды в WSL2 (`src`, `out`, `repo` — абсолютные пути к DJI, пустому каталогу вывода и этому репозиторию):

```bash
export ARCH=arm CROSS_COMPILE=/path/to/gcc-4.9.4-nolibc/arm-linux-gnueabi/bin/arm-linux-gnueabi-
cp rel.config "$out/.config"
make -C "$src" O="$out" olddefconfig
make -C "$src" O="$out" HOSTCFLAGS=-fcommon modules_prepare
make -C "$src" O="$out" HOSTCFLAGS=-fcommon KCFLAGS=-g drivers/usb/gadget/ether.o
# Python 3 с пакетом python3-pyelftools
python3 "$repo/tools/build/compare_usb_layouts.py" \
    "$repo/1.10.9/lib/modules/3.10.71/kernel/drivers/usb/gadget/g_ether.ko" \
    "$out/drivers/usb/gadget/ether.o"
```

Для всех девяти структур совпали размер и расположение **163 членов**, включая имена и положения битовых полей. Проверка отклоняет файл без определений DWARF (проверено на `libcomposite.ko`). Получились `UTS_RELEASE="3.10.71"` и SHA‑256 `.config` `1371a54f3b8af6ae96542660de3febdaef4804ec91279b1c59c3fb6dd8c1a559`. `olddefconfig` дополнительно включил `CONFIG_ARM_ERRATA_754322=y`, `CONFIG_ARM_ERRATA_775420=y` и `CONFIG_RPMSG_TRANSFER=m`. Сверялись позиции членов, **не** сигнатуры функций/экспортов или все типы ядра. Это основание использовать заголовки для следующего стендового прототипа; загружаемый `.ko` не создавался.

**По `ambarella_udc.ko`:** `strings` даёт `ep0-out` (одна из сторон управляющего EP0), `ep1in-bulk`…`ep15in-bulk` кроме **`ep4in-int`**, `ep1out-bulk`…`ep15out-bulk`. Это 15 кандидатов IN и 15 OUT сверх EP0, **не** 30 доказанно одновременных каналов. В `ambarella_udc_probe` инициализируется таблица из 32 записей (включая обе стороны EP0); предел профиля — High Speed (значение `3` на `0x27a4`, `USB_SPEED_HIGH` из Linux `include/uapi/linux/usb/ch9.h`), фактическую скорость измерить на хосте. В `ambarella_udc_ep_enable` (`0x7d4`, в т.ч. `0x83c`, `0x8c4`–`0x90c`, `0x984`–`0x990`) тип программируется из младших двух бит `bmAttributes`; из `wMaxPacketSize` берутся младшие 11 бит. Название `-bulk` не доказывает аппаратный запрет программирования другого типа, но и выставление типа не доказывает передачу или несколько транзакций за микрокадр.

**Linux autoconfig:** [`epautoconf.c` в DJI](https://github.com/sin5678/DJI_Ambarella_Linux/blob/e27b678e50fcd5836c072365815288ae03e4d6e1/drivers/usb/gadget/epautoconf.c) учитывает направление и суффикс. Подтверждение для **целевого** `libcomposite.ko`: внутренний матчинг перед `usb_ep_autoconfig_ss` (`0x5a8`, проверка iso на `0x670`) при типе ISO для имени с суффиксом требует `s` в `-iso`; ветка `strcmp` на `0x61c` относится к interrupt, не ISO. В списке YI нет `-iso`, так что штатное автоназначение ISO на этом наборе имён не сработает. Заменой суффикса нельзя доказать работу ISO. У родственного DJI драйвера [другие имена, ISO IN DMA/IRQ и комментарий о суммарном IN FIFO `576 * 4` байт](https://github.com/sin5678/DJI_Ambarella_Linux/blob/e27b678e50fcd5836c072365815288ae03e4d6e1/drivers/usb/gadget/ambarella_udc.c); переносить этот лимит и поведение на YI как измеренные нельзя. Команды для сверки:

```bash
strings -a ambarella_udc.ko | grep -E '^ep[0-9]'
arm-linux-gnueabi-objdump -dr ambarella_udc.ko | less   # probe, ep_enable, queue, irq
arm-linux-gnueabi-objdump -dr libcomposite.ko | less    # 0x5a8–0x894, usb_ep_autoconfig_ss
```

**Следствие:** разумный Linux-кандидат — одна функция UVC, VS на **bulk IN**; если нужен VC status endpoint, для него отдельно проверить interrupt IN. Выбрать один небольшой согласованный формат с тестовым счётчиком; [Windows `usbvideo.sys`](https://learn.microsoft.com/en-us/windows-hardware/drivers/stream/usb-video-class-driver-overview) поддерживает bulk и YUY2, но это не тест YI. Для микрофона UAC нужен минимум отдельный **isochronous IN**; классовые запросы идут через EP0. Одновременный вариант — один composite gadget с разными адресами и подтверждённым расписанием, а не одновременно два независимых `g_*`: в [`udc-core.c`](https://github.com/sin5678/DJI_Ambarella_Linux/blob/e27b678e50fcd5836c072365815288ae03e4d6e1/drivers/usb/gadget/udc-core.c) на UDC один `driver`. Сначала изолированное испытание ISO IN, затем bulk-видео + ISO-аудио; отдельно измерить скорость шины, фактические `wMaxPacketSize`/`bInterval`, очереди/DMA/FIFO, ошибки и стабильность. Наличие `g_acm_ms` говорит лишь о поставляемом ACM+MSC, а `g_ether` — о сети (bulk, при соответствующей конфигурации ещё interrupt), не об UVC/UAC.

## Files, USB-сеть и Wi‑Fi Live

- **Files наблюдался на устройстве до этой работы:** `USB CONNECTED`, остановка Live, на Windows — `USBSTOR\DISK&VEN_XIAOYI&PROD_SPORTCAMERA_2` (локальный `E:\Devices\yi-camera\README.md`, также [журнал](experiments.md)). В RTOS есть строки `HMSG_USB_DETECT_CONNECT`, `USB_MODE_MSC`, `ApplibUsbMsc_ClassInit`, `AmbaUSB_Class_Msc_Mount`; это указывает на путь MSC на стороне RTOS, но не доказывает, кто владеет PHY при каждом переходе. В Linux не найден вызов `usb_msg_dev.sh` из init/Live. Этот скрипт собирает временный FAT-образ `/tmp/usb` и передаёт **его** `g_mass_storage`, а не карту. `usb_mass_storage.sh` — противоположная роль USB **host**, не Files. Не вызывать ни один для возврата в Files; не экспортировать карту вручную одновременно с локальным `ambafs`.
- [`wifi_start.sh`](../1.10.9/usr/local/share/script/wifi_start.sh#L16) накладывает `/tmp/FL0/wifi.conf`, затем `/tmp/SD0/wifi.conf` на `/tmp/wifi.conf`. [Заводские значения psolyca](../1.10.9/usr/local/share/script/wifi.conf#L67) — `ETHER_MODE=no`, `ETHER_KEEP_WIFI=yes`. При `ETHER_MODE=yes` [старт Wi‑Fi](../1.10.9/usr/local/share/script/wifi_start.sh#L119) сначала вызывает [`usb_ether.sh start`](../1.10.9/usr/local/share/script/usb_ether.sh#L40): пишет `device` в `/proc/ambarella/usbphy0`, вызывает [`insert_usb_modules.sh`](../1.10.9/usr/local/share/script/insert_usb_modules.sh) и делает `modprobe g_ether`, поднимает `usb0`, запускает DHCP-клиент либо статический IP + `dnsmasq`. `ETHER_KEEP_WIFI=no` пропускает запуск Wi‑Fi и уведомляет RTOS `net_ready`; `yes` продолжает Wi‑Fi. Скрипт сам по себе не подтверждает успешный `modprobe`/bind, IP или маршрут трафика.
- [`rtmp.sh`](../1.10.9/usr/local/share/script/rtmp.sh#L54) разбирает `+sta`/`+ap` и `+usb`/`-usb`; последние могут отдельно вызвать USB start/stop на основании **начального** состояния `usb0`. [`usb_ether.sh stop`](../1.10.9/usr/local/share/script/usb_ether.sh#L59) опускает `usb0` и удаляет `g_ether`, но не восстанавливает прежний режим PHY. [`wifi_stop.sh:60`](../1.10.9/usr/local/share/script/wifi_stop.sh#L58) содержит `"yes"]` без пробела перед `]`, поэтому на ветку остановки `g_ether` не полагаться. [`rtmp.stop.sh`](../1.10.9/usr/local/share/script/rtmp.stop.sh) может сохранить существовавшую сеть. Для эксперимента начинать с чистого холодного старта и не полагаться на переход из активного Live, снятие питания USB или one-line `rmmod` для восстановления Files.
- На `Z16V13L` подтверждён RTMP **по Wi‑Fi** при подключённом USB и `ETHER_MODE=yes`, `ETHER_KEEP_WIFI=yes`: сперва Live по `+sta`, потом кабель. Windows в этой записи не показала RNDIS. Автор [обсуждает RNDIS](https://dashcamtalk.com/forum/threads/yi-4k-z16vxxl-custom-firmware-and-more-update-20-12-20-release-1-10-52-ethernet-over-usb.35439/); даже успешный RTMP по `usb0` был бы USB-сетью, не UVC. Видео/звук из RTOS для Linux: [`S50service`](../1.10.9/etc/init.d/S50service) запускает `AmbaNetFifoDaemon`; `strings 1.10.9/usr/bin/liveMediaServer` показывает `AmbaNetFifo_GetMediaStreamIDList`, `AmbaVideoStreamSource`, `AmbaAudioStreamSource`, `H264` и `AAC`. Это указатели на кодированный поток; не доказательство наличия сырого кадра или PCM, пригодных для USB и доступных в нужном режиме.

## Диагностика по SSH

[SSH по Wi‑Fi](../tools/usb-debug/wifi/README.md#результат-на-камере) подтверждён
на `Z16V13L` в Station. Через него прочитаны версия ядра, загруженные USB-модули
и состояние UDC. Dropbear слушает точный IPv4 и фильтрует вход по `wlan0` через
`SO_ATTACH_FILTER`: в ядре камеры `CONFIG_NETDEVICES` отключён, поэтому
`SO_BINDTODEVICE` недоступен. Команды `status` и `usb` читают телеметрию,
не меняя режим USB. Сохранение SSH при подключении кабеля или переключении
в UVC ещё не измерялось.

## Что взять из `origin/dev` для диагностики

- **Старые бинарники из `4d3962e`:** `dropbear -V` и `scp` (вывод справки) запустились под QEMU Cortex‑A9 с библиотеками базового rootfs. Это Dropbear `2020.81`; соединение и передачу файлов с этой сборкой не проверяли. Подтверждённый канал диагностики использует отдельную сборку Dropbear и не требует `scp`.
- **Автозапуск из `522d530` не переносить:** `S99ssh` вызывает `dropbear -B` (разрешает пустые пароли), в базовом `/etc/shadow` поле пароля root пустое, а два штатных host key лежат в Git и одинаковы в обеих ветках. Кабель и первый допущенный офлайн-снимок от SSH не зависят.
- **Идея `ETHER_KEEP` из `3fe7576` годится только для отдельного опыта с USB-сетью:** оставить `g_ether` во время остановки Wi‑Fi. На штатном конфиге `dev`, даже если задать `ETHER_KEEP=no`, `grep "ETHER_KEEP" | cut -c 12-` выдаёт две строки (`WIFI=yes` и `no`) и сравнение с `no` проваливается. Для работы режима нужны точное чтение ключа и проверка остановки DHCP в `rtmp.stop.sh`, который при остановке сети вызывает `killall udhcpc`. Для UVC `g_ether` должен освободить контроллер, поэтому для Webcam эту настройку включать не нужно.

## Отдельный USB Debug через CDC ACM

В `v1.10.52` уже есть [`usb_console.sh`](../1.10.9/usr/local/share/script/usb_console.sh) и модули `g_serial.ko`, `u_serial.ko`, `usb_f_acm.ko`. `readelf -p .modinfo` показал у `g_serial` `use_acm` (по умолчанию включён), `n_ports` (по умолчанию 1), зависимость `libcomposite` и `vermagic=3.10.71 preempt mod_unload ARMv7`; `usb_f_acm` регистрирует `usbfunc:acm` и использует `u_serial`, в котором есть `ttyGS`. Штатная строка запуска консоли `ttyGS0` в `inittab` закомментирована. Готовый скрипт останавливает `syslogd`, меняет режим PHY, запускает `getty` от root и перенаправляет системный лог. Для первого Debug-кандидата он не подходит без изменений.

В `g_serial.ko` видны VID `0525` в `.data` и PID `a4a7` в ветке `use_acm` функции `init_module`. На уровне **устройства** ветка выставляет класс `02`, а поле `bDeviceSubClass` в шаблоне равно `00`; интерфейс CDC ACM описывается отдельно. На этом ПК `usbser.sys` есть, но локальный `usbser.inf` матчится на `USB\Class_02&SubClass_02` (и вариант с протоколом 01), отдельного совпадения по `VID_0525&PID_A4A7` среди установленных INF не найдено. Поэтому назначение `usbser` и появление `COM` — критерии пробы, а не подтверждённое свойство этого модуля на Windows. См. [документацию Microsoft](https://learn.microsoft.com/en-us/windows-hardware/drivers/usbcon/usb-driver-installation-based-on-compatible-ids).

**План Debug:** сначала один COM-порт с коротким диагностическим сообщением из RAM, без `getty`, смены настроек во flash, записи журнала на SD и переименований в `ambafs`. Первая проба должна показать появление порта, чтение сообщения, возврат в Files и отсутствие конфликта за PHY. Для Windows подготовлен [приёмник COM](../tools/usb-webcam/read-usb-console.ps1): читает указанный порт, ограничивает время, сохраняет байты на ПК без перезаписи. Проверены синтаксис и отказ для отсутствующего/неверного порта; реальные CDC ACM и данные пока не проверены. Изменения на камере — только после отдельного [допуска](testing.md).

`g_serial` и `g_ether` полезны как отдельные режимы, но оба занимают UDC. При переключении в самостоятельный bulk-UVC канал USB Debug пропадёт. Wi‑Fi SSH позволяет читать состояние контроллера; перед использованием во время bind UVC нужно проверить, что канал сохраняется при переключении USB.

## Дополнительная ветка: UVC в RTOS, не в Linux gadget

- **Данные в обоих `_part_lrtos.a9s`**, даже несмотря на разные хеши разделов: `USB_MODE_UVC Detect Start/Stop`, `rec_connected_cam_uvc_start`, `AppUvcd_PushVideoFrame`, `uvcd_send_h264_frame`, `USB_UVC ... AmbaUSB_System_ClassHook`, подсказка `usb_mode [msc/amage/uart/uvc]`. Шаблоны VideoControl/VideoStreaming (`bInterfaceClass=0x0e`) содержат interrupt IN `0x82` и bulk IN `0x81`, варианты bulk max packet 512/64 байта. В этих шаблонах два видеоинтерфейса, UAC в них нет. Маркеры форматов — MJPEG и в части шаблонов GUID H264; не утверждение о формате, который выберет Windows, или даже о том, какой шаблон реально выставляется. Пример семибайтовых дескрипторов с офсетами официального и кастомного разделов (не адресами в памяти):

  | Офсет | Байты | Тип |
  |---|---|---|
  | `0x5e5aa4` | `07 05 82 03 10 00 0f` | interrupt IN, 16 байт |
  | `0x5e5c1b` | `07 05 81 02 00 02 00` | bulk IN, 512 байт |
  | `0x5e5e53` | `07 05 81 02 40 00 00` | bulk IN, 64 байта |

  В `v1.10.52` цепочка `bLength` от `0x5e5a20` до `0x5e5c22` разбирается как шаблон устройства `4255:00bf`: два интерфейса, по три записи формата кадра MJPEG (`0x07`) и frame-based H264 (`0x11`), поля размеров 848×480, 1280×720, 1920×1080 и интервал по умолчанию 333333 × 100 нс. **Это не измеренные режимы камеры:** в дескрипторе конфигурации `wTotalLength` равен нулю, поэтому эти байты не готовы к выдаче хосту без доработки во время исполнения. В сохранённых устройствах этого ПК `USB\VID_4255&PID_00BF*` не найден; реальная запись Files имеет другой ID (`070a:4026`).

- **Статическая трассировка переключателя:** при базе RTOS `0xa0100000` (см. [заметки по разбору YI 4K](https://github.com/irungentoo/Xiaomi_Yi_4k_Camera/tree/master/firmware_unpacker)) таблица по смещению `0x46b57c` связывает строку `usb_mode` с `0xa01a8e88`. В той же таблице есть `rtmp_start` (`0x46b4d4`), для которого [публичный пример `autoexec.ash`](https://github.com/ddimensia/yi_4k_hacks/blob/e338086bc2505623addb76dd9e575881baaf4716/autoexec.ash#L22) использует семейство `t ants`; регистрация `ants` видна у `0xa01ace50`. Обработчик сопоставляет `msc`/`amage`/`uart`/`uvc` со значениями 0/1/2/3, записывает байт настройки по `+0x77` и вызывает `0xa018c6d8`. Этот вызов при определённых условиях уходит в запись данных настроек в раздел (индекс 9; цепочка `0xa018c630` → `0xa04a0a14` → `0xa04a006c`, где строка диагностики на смещении `0x52f3f0` называет `AmbaNFTL_Write`). Поэтому **считать переключение потенциально постоянным**, а извлечение microSD — недостаточным откатом. Ничего из этого на камере не вызывалось.

```bash
for d in rel stock; do
  p=$d/_part_lrtos.a9s
  strings -a -t x "$p" | grep -Ei 'USB_MODE_(MSC|UVC)|USB_MODE \[|AppUvcd|uvcd_send|ApplibUsbMsc_ClassInit|HMSG_USB_DETECT_CONNECT'
  for off in 0x5e5aa4 0x5e5c1b 0x5e5e53 0x46b57c 0x52f3f0; do
    od -An -tx1 -j $((off)) -N 8 "$p"
  done
done
arm-linux-gnueabi-objdump -D -b binary -m arm -EL --adjust-vma=0xa0100000 \
    --start-address=0xa01a8e88 --stop-address=0xa01a8f94 rel/_part_lrtos.a9s
# Повторить с диапазонами 0xa01ace50..0xa01ace68, 0xa018c630..0xa018c6f8, 0xa04a0a14..0xa04a0a54 и 0xa04a006c..0xa04a00a0.
```

Это сильное основание исследовать **нативный** RTOS UVC прежде чем переносить целый Linux multimedia stack, но **не** основание сразу переключить настройку. Для отдельной будущей пробы сначала обосновать чтение исходного режима и независимый способ вернуть **его точное значение** (даже при отсутствии UVC-энумерации/Files); затем заново пройти допуск для точных файлов и сценария. Не совмещать такое испытание с Linux gadget, не считать `msc` безопасным сбросом без проверки исходного значения.

## Следующая обратимая проба: сначала инвентаризация, затем bulk-UVC

1. **Аппаратная инвентаризация без перехвата UDC.** Подготовить минимальный `bootcmd.sh` только для чтения с отдельной microSD, после [допуска](testing.md). [`S99postboot`](../1.10.9/etc/init.d/S99postboot) выполняет `/tmp/SD0/bootcmd.sh` через временную копию; [`S50service`](../1.10.9/etc/init.d/S50service) монтирует `ambafs c:` на `/tmp/SD0`. Зафиксировать на холодном старте и в штатно выбираемых режимах (сначала пассивно на хосте, не экспортируя карту параллельно с записью лога): `uname -a`, `/proc/cpuinfo`, хеш распакованного `/proc/config.gz`, `/proc/modules`, чтение `/proc/ambarella/usbphy0` и `/proc/ambarella/udc` если есть, `/sys/class/udc/*/{state,current_speed,maximum_speed}` если есть, отфильтрованный USB `dmesg`. На хосте — USBView или `lsusb -v` плюс скорость `lsusb -t`, классы, адреса и типы **выставленных** endpoint до/после VBUS в Files и при согласованной проверке Live. Сырые логи и конфиг Wi‑Fi не публиковать. Отсутствие sysfs атрибута или модуля в снимке не равно отсутствию канала; Files может обслуживаться RTOS. Такая проба сверяет, что реально загружено и когда Linux видит UDC; она не гарантирует, что RTOS освободила PHY, и **не** доказывает UVC.
2. **Без камеры подготовить ограниченный кандидат.** Минимальный Linux composite UVC-модуль с тестовым источником, без `g_webcam`/V4L2/ALSA как обязательных зависимостей, один низкополосный bulk IN, без сенсора, звука, RTMP и записи во flash. Проверить и зафиксировать экспортируемый API/ABI, дескрипторы для заявленных USB-скоростей, Probe/Commit и контроль на EP0, пакетизацию, счётчик, detach и тайм-аут. Начинать с разрешённого холодного старта, достаточного заряда, без действующих Files/RTMP/`g_ether`, без `+usb` и без `ETHER_MODE=yes` в тестовом конфиге. Кандидат не должен забирать контроллер у активного владельца: отказ при занятом UDC, активной записи или неопределённом состоянии. Загрузка только в RAM с opt-in на второй карте по `bootcmd.sh`; никаких замен `ambarella_udc`, `lnx`, `lrtos`, записи в разделы или RTOS `usb_mode`. Перед допуском определить безопасное переключение PHY, проверку единственного владельца и отмену при USB/NAND/SD конфликте.
3. **Успех и остановка.** При проверенной совместимости и отдельном разрешении запустить короткую пробу: bind к штатному Ambarella UDC; USBView/`lsusb -v` видит VC/VS и bulk IN, Windows загружает `usbvideo.sys`, «Камера» показывает **движущийся** счётчик при выключенном Wi‑Fi; после одного контролируемого переподключения изображение возвращается. Отдельно записать «модуль не загрузился» (ABI), «bind/энумерация не прошли» и «класс распознан, кадров нет» — ни один отрицательный результат сам по себе не доказывает необходимость замены ядра. При отказе bind, повторном reset, зависании, kernel oops или риске для SD прекратить (без повторных попыток): штатное отключение/остановка если доступно; отсоединить USB, выключить, убрать тестовую microSD, включить с рабочей картой и сверить Files и Wi‑Fi Live по [возврату](recovery.md). Не изменять и не вынимать карту при записи или активном Files. В отдельной последующей пробе решать ISO IN, затем UVC+UAC.

**Допуск:** сначала проверки отказов без камеры, diff и SHA-256 именно поставляемых файлов, независимый `yi-camera-review`, явный вердикт в [журнале](experiments.md), и только затем копирование на тестовую карту со сверкой хешей. На этом этапе не сделано ни одной операции на камере или карте.
