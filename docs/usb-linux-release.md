# 19г — что Linux знает об освобождении USB

**Z16V13L, psolyca v1.10.52: до переключения PHY и загрузки UDC не найден
штатный признак, по которому Linux может подтвердить освобождение USB
RTOS и удержание этого состояния.** Ни отказ `modprobe`, ни успешный
`rmmod ambarella_udc` не означают возврат IRQ 4. Даже отдельное изменение
владельца IRQ не возвращает Files. При занятости или неизвестном состоянии
не начинать переключение, в том числе не использовать загрузку модуля как
пробу. См. [19а](usb-boot-order.md) и [19б–19г](usb-handoff.md).

## Что можно увидеть до переключения

| Наблюдение | Что оно сообщает, чего не сообщает |
|---|---|
| `/proc/ambarella/usbphy0` | Встроенный драйвер PHY создаёт запись в `0x402b1600…1620`. Чтение (`0x402b109c → 0x402b10c0`) выводит `port is %s: phy is %s` (`HOST`/`DEVICE`) из поля драйвера и бита регистра. Даже `DEVICE` не различает RTOS MSC и Linux gadget. Запись (`0x402b117c`, ветки до `0x402b1340`) меняет состояние порта и регистры, не ждёт RTOS. Сам probe встроенного PHY также пишет регистры (`0x402b1640…16b0`); чтение не описывает историю инициализации или восстановления. |
| `/proc/modules`, `/proc/interrupts`, `/proc/ambarella/udc`, `/sys/class/udc`, `usb0` | Состояние Linux. В частности, `ambarella_udc_proc_show` (`.text+0x370`) читает поля структуры Linux UDC. `proc_create_data` для `udc` вызывается на `+0x2b14` **после** захвата IRQ и **до** регистрации UDC; `AMBUDC_*` в uevent тоже формирует сам драйвер. Пустые списки, отсутствие счётчика, модуля, интерфейса или gadget не исключают RTOS MSC, начатый опрос VBUS или очередь событий. |
| Владелец IRQ 4 | `boss_get_irq_owner` (`0x40020ad0`) читает бит общей таблицы, которым пользуется и RTOS (`0xa03cf75c`). Это достоверно для **бита IRQ**, не для PHY, класса, очереди или карты. Getter экспортирован для ядра; в проверенных скриптах, `SendToRTOS` и путях PHY/UDC нет вызываемого из shell запроса этого бита или подтверждения освобождения всего USB. |
| `c:` смонтирован / каталог `SD0` существует | [`S50service`](../1.10.9/etc/init.d/S50service#L5) создаёт каталог заранее и [монтирует](../1.10.9/etc/init.d/S50service#L15) `ambafs c:` на `/tmp/SD0` и `c:/dcim` отдельно. `ambafs.ko` содержит `ambafs_mount`, `ambafs_rpmsg_exec` и `rpmsg_send_offchannel_raw`; это доступ к файловой службе RTOS, не передача карты из MSC и не барьер для доступа Windows. Отсутствие Files или носителя на ПК также не доказывает, что в RTOS нет начатой регистрации. |
| Стадия init, resume, `boot_done`, `net_ready` | [`rcS`](../1.10.9/etc/init.d/rcS#L7) идёт по `S??*` без проверки `USB free`. `S51hibernation` ссылается на [`ambernation.sh`](../1.10.9/usr/local/share/script/ambernation.sh): `sync`, `drop_caches`, `disk` в `/sys/power/state`, затем синхронизация RTC. [`preload.sh`](../1.10.9/usr/local/share/script/preload.sh) перед ним не грузит UDC. В RTOS есть отдельная ветка `Hibernation image loaded!!` (`0xa03ced20`), а в Linux ветка завершения/восстановления гибернации `0x4001daec…0x4001db3c`; это не подтверждение USB-передачи. [`S99bootdone`](../1.10.9/etc/init.d/S99bootdone#L8) посылает уведомление раньше [`S99postboot`](../1.10.9/etc/init.d/S99postboot#L3); [`wifi_start.sh`](../1.10.9/usr/local/share/script/wifi_start.sh#L119) посылает `net_ready` уже после вызова USB-скрипта, не проверив его результат. `SendToRTOS` импортирует `AmbaEventNotify_{Init,Send,Release}`, не предоставляет запроса о завершении MSC/остановке VBUS. |

Положительное свидетельство Files или занятого Linux gadget — причина не
переключать. Обратное неверно: даже если в момент чтения все признаки
«тихие», RTOS может продолжить начатый опрос или поставить новое событие
между проверкой и запуском. В [19б](usb-handoff.md#что-проверили-на-arm)
это произошло даже после изменения IRQ: второе чтение владельца на
`0xa04b342c` только выбирает сообщение журнала, затем вызывается callback.
`usb_con` (`0xa01abc20 → 0xa04b2e68`) задаёт вход опроса VBUS
в `0xa1a49564`, а не возвращает Linux подтверждение остановки RTOS.
Нужен подтверждённый переход, который удерживает VBUS/очередь/отложенный
старт, завершает MSC и исключает параллельный доступ к тому, а не снимок
отдельных признаков.

## До первой операции с USB

* Ethernet: [`usb_ether.sh start`](../1.10.9/usr/local/share/script/usb_ether.sh#L40)
  первым действием с USB пишет `device` в `usbphy0`. Только потом вызывает
  `insert_usb_modules.sh`, `modprobe g_ether` и настраивает сеть. Нет
  предварительной проверки владельца и нет остановки на ошибке записи PHY
  или предыдущей команды загрузки.
* `usb_owner 1` — не чтение: RTOS записывает запрошенное значение
  (`0xa0245c00`, адрес `0xa144532c`) и через `0xa03c8f80` запрашивает
  [`insert_usb_modules.sh start`](../1.10.9/usr/local/share/script/insert_usb_modules.sh#L10).
  Скрипт сам не пишет `usbphy0`, но сначала пробует [host EHCI](../1.10.9/usr/local/share/script/insert_usb_modules.sh#L21),
  затем [UDC](../1.10.9/usr/local/share/script/insert_usb_modules.sh#L27).
  DTB связывает EHCI (`interrupts = <73 4>`) и UDC
  (`udc@60006000`, `interrupts = <4 4>`) с **одним** `amb,usbphy = <0x0d>`
  (`usbphy@70170050`). В поставляемом EHCI probe вызывает callback PHY
  (`.text+0x1ab4`, инициализация с записью регистров), затем
  `boss_set_irq_owner` для IRQ EHCI (`+0x1ac8`), до `usb_add_hcd`.
  То есть даже без `echo device` побочные эффекты могут начаться до UDC.
* `ambarella_udc_probe` (`.text+0x260c`) получает IRQ через
  `platform_get_irq` (`+0x26e4`, хранит в `udc+0xc`) и PHY через
  `devm_usb_get_phy_by_phandle` (`+0x2728`). В ABI совпадает поле `+0x38`
  PHY: встроенный драйвер заполняет его адресом `0x402b1968` на `0x402b147c`,
  UDC вызывает его на `+0x2744`. Этот код пишет регистры. Следом `+0x2758`
  вызывает сброс (`+0x25c8`, установка и сброс бита `0x20000000` второго
  ресурса DTB, `0x70170088`) **до** `boss_set_irq_owner(irq, 1, 1)` на
  `+0x2a4c`. Старт UDC меняет контроллер прежде, чем известно, удастся ли
  запросить IRQ или зарегистрировать gadget. `4` — номер в DTB и в опросе
  RTOS. Linux VIC создаёт линейный домен и последовательно заводит
  отображения аппаратных IRQ (`0x405392b8…0x4053932c`, начальная подсказка
  аллокатору — сам номер, `0x400878ec…0x40087918`). Стенд использует ожидаемое
  отображение 4 → 4, фактическое `platform_get_irq` на камере не измеряли.

## Отказ, выгрузка и явный возврат IRQ — разные операции

| Путь | Что происходит в целевом коде |
|---|---|
| Ошибка UDC probe **до** `+0x2a4c` | Этот probe не меняет владельца IRQ 4, но отказ, например при выделении DMA (`+0x29c4/+0x29dc/+0x29fc`), уже после вызова PHY и сброса. Не считать, что «ничего не изменилось». |
| Ошибка UDC probe **после** `+0x2a4c` | Отказы `devm_request_threaded_irq` (`+0x2a80 → +0x2c80`), создания `/proc/ambarella/udc` (`+0x2b14 → +0x2b74`) и `usb_add_gadget_udc_release` (`+0x2b34 → +0x2b40`) сходятся в освобождении DMA и возврате ошибки. Обратного `boss_set_irq_owner` нет. Успешный Linux-запрос IRQ регистрирует devres callback `0x40085650` (`devm_request_threaded_irq` = `0x400855b4`); callback передаёт `irq, dev_id` в `free_irq` (`0x40082944`). Удаление Linux-обработчика при очистке devres не равно смене владельца. |
| Bind/настройка Ethernet не удались либо выполнен `usb_ether.sh stop` | К этому моменту IRQ мог быть у Linux. [`stop`](../1.10.9/usr/local/share/script/usb_ether.sh#L59) останавливает DHCP, опускает `usb0` и просит удалить `g_ether`, не выгружает UDC, не возвращает PHY или IRQ. |
| `usb_owner 0` | RTOS просит выполнить [`remove_usb_modules.sh`](../1.10.9/usr/local/share/script/remove_usb_modules.sh), а не изменить бит IRQ. На ARM RTOS `0xa03c9080…9088` при необходимости создаёт клиент Util (`0x20000001`, версия `1`), `0xa03c91f8…9204` вызывает процедуру `2`. [`S50service`](../1.10.9/etc/init.d/S50service#L33) запускает `ipcbind` и `util_svc`. В `util_svc` (`AmbaRpcProg_Util_Exec2_Svc`, `0x10e0c`, зависимость от `libambaipc.so`) вызов `system` и ответ о результате команды, не о контроллере. Скрипт не удаляет `g_ether`, тестирует читаемость файлов `.ko`, а поздняя успешная команда может скрыть ранний отказ `rmmod`. Даже ошибку RPC обработчик AmbaShell не возвращает вызывающему (`0xa0245c04…0c`). |
| Выгрузка UDC действительно состоялась | `cleanup_module` вызывает `platform_driver_unregister`; `ambarella_udc_remove` (`+0xa4c`) вызывает `usb_del_gadget_udc`, удаляет таймер и proc-запись, освобождает DMA. В `udc-core.ko` `usb_del_gadget_udc` (`+0xc2c`) снимает Linux gadget/устройства; `ambarella_udc_stop` (`ambarella_udc.ko +0x1688`) гасит работу UDC и чистит поля драйвера. Нет записи роли через PHY и нет обратного вызова `boss_set_irq_owner`. Проверка **всех** целевых `.ko` нашла этот импорт только в EHCI и UDC, по одному вызову передачи **Linux** в probe. |
| UDC при suspend/resume | `ambarella_udc_suspend` (`+0x2e14`) вызывает `disable_irq`, `ambarella_udc_resume` (`+0x2ca8`) вызывает PHY init, сбрасывает UDC и делает `enable_irq`. Ни то, ни другое не является передачей владельца. В ядре BOSS пути маскирования Linux (`0x40020c74`, `0x40020b9c`) меняют бит `+0x80`, не поле владельца `+0x20`. Suspend/resume всей системы не запускались. |

**Что делает явный kernel helper.** В целевом Linux `boss_set_irq_owner`
(`0x40020d4c`) при втором аргументе `0` очищает бит `irq % 32` по
`table + 4*(irq/32) + 0x20` и устанавливает его в поле `+0x60`
(`0x40020d90…dd8`); предыдущий бит `+0x80` не восстанавливает. При третьем
аргументе ненулевом для IRQ 4 ещё записывает `0x10` в VIC
`0xe0003010` (`0x40020f04…0c`, **разрешение** линии). Направление сверено
по целевому RTOS: `[USBD] Enable USB ISR.` → `0xa04964b0` → запись в
VIC `+0x10` на `0xa0497584`; `Disable USB ISR` → `0xa04964b8` → `+0x14`
на `0xa04975b4`. При третьем аргументе `0` helper не делает записи в VIC.
`boss_get_irq_owner(4)` на Linux и RTOS затем видит `0`. Это смена бита и
маски/запись в контроллер прерываний, **не** восстановление исходного
снимка контроллера, PHY, USB-приложения или карты. Разрешение линии не
ждёт, пока Linux перестанет использовать UDC, и не сбрасывает возможное
ожидающее прерывание.

Офлайн исполнили этот helper и следующий опрос VBUS с общей моделью таблицы.
После возврата IRQ при высоком VBUS опрос снова мог выдать CONNECT,
если предыдущее значение было 0. При уже учтённом высоком VBUS CONNECT не
выдан на проверенном проходе. Следовательно, возврат IRQ не создаёт
обязательного нового фронта, не отменяет очередь и не гарантирует Files.
Для будущего обратимого протокола отдельно нужны: остановка Linux gadget и
проверка фактического удаления UDC, согласованные восстановление PHY/IRQ
и возобновление RTOS, затем независимое подтверждение Files и состояния
данных. Штатный набор команд не обеспечивает этой последовательности.

## Воспроизведение офлайн

Начальный HEAD `a3fc33d`. Источник — `base-tree` и `base-parts`, извлечённые
из релиза по [протоколу](build.md), не SDK. Адреса ядра от `0x40008000`,
RTOS от `0xa0100000`; у `.ko` смещения в `.text` до применения релокаций.
Контрольные SHA-256:

| Файл | SHA-256 |
|---|---|
| `_part_lnx.a9s` | `d2a56ebe33f42866466b37b4a8ac29cf79a5c60c035ea776c431567ddeec1f7f` |
| `_part_lrtos.a9s` | `c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141` |
| `_part_fdt.a9s` | `3c0ecea9d98f0f60051811bbf58a41ab049f73335b53eafb70cedf9a28454e9f` |
| `ambarella_udc.ko` | `52fa226e897cbe7e454116220558841cb719215d936c9154ab3c35c27e629608` |
| `ehci-hcd.ko` | `5fbed13f56a1bc1a9b0155bcb76c66fef1b94e98a2c6843b3551bb7f3b3a756a` |
| `usr/bin/util_svc` | `a32198c68fe4f8bcd334da7fe558b3f8e81543db4ea36846ffaa1efaa7d74e06` |

Статическая сверка в WSL (`binutils-arm-linux-gnueabihf`, `device-tree-compiler`;
здесь дизассемблирование/разбор DTB выполнены эквивалентно через Capstone
5.0.6, pyelftools 0.32 и чтение FDT):

```bash
cd ~/yi-build-stage2
dtc -I dtb -O dts base-parts/_part_fdt.a9s |
  grep -A8 -E '(udc|usbphy|ehci|sdmmc0|sdmmc1)@'
cd base-tree
k=lib/modules/3.10.71/kernel/drivers/usb
u=$k/gadget/ambarella_udc.ko
readelf -h -A -p .modinfo -rW "$u"
readelf -rW "$k/gadget/udc-core.ko" "$k/usb-common.ko" |
  grep -E 'ksymtab_gpl|usb_(del_gadget_udc|add_gadget_udc_release|state_string)'
find lib/modules/3.10.71 -name '*.ko' -exec grep -al boss_set_irq_owner {} +
arm-linux-gnueabihf-objdump -dr "$u"
arm-linux-gnueabihf-objdump -dr "$k/host/ehci-hcd.ko"
arm-linux-gnueabihf-objdump -d usr/bin/util_svc
arm-linux-gnueabihf-objdump -D -b binary -m arm --adjust-vma=0x40008000 \
  --start-address=0x40020ad0 --stop-address=0x40020f34 ../base-parts/_part_lnx.a9s
```

ABI: UDC — ELF32 LE, ARM EABI5/ARMv7-A, `vermagic=3.10.71 preempt mod_unload
ARMv7`, `depends=udc-core,usb-common`; совпадает с `modules.dep` и поставляемыми
зависимостями (`usb_{add_gadget_udc_release,del_gadget_udc}` и
`usb_state_string` проверены по `.rel__ksymtab_gpl`). В ядре пары
`value/name` экспорта по `0x404ef7a0` и
`0x404ef7d8` дают адреса getter/setter, а в UDC релокация `R_ARM_CALL`
к setter только `+0x2a4c`. Анализ полей PHY `+0x38`, UDC `+0xc` и таблицы
владения проведён по этим бинарникам; это не подтверждение ABI для модуля
из другого SDK и не тест реальной загрузки.

[ARM/QEMU `test-usb-owner.sh`](../tools/usb-debug/reboot/test-usb-owner.sh)
на `a3fc33d` — **4/4** с распакованным `base-tree`: BusyBox ARM в
одноразовом chroot, команды модулей/сети подменены, `/proc` — каталог,
ни одного настоящего модуля внутри. Команда из корня:
`wsl -d Ubuntu-22.04 -u root -- bash tools/usb-debug/reboot/test-usb-owner.sh /home/gleb/yi-build-stage2/base-tree`
(для результата 4/4 нужна версия скрипта из указанного HEAD).

Дополнительная проверка возврата **только в Unicorn** (`unicorn==2.1.4`,
Windows PowerShell, из корня репозитория). Использует [стенд 19б/в](../tools/usb-debug/reboot/test-usb-handoff.py)
из начального HEAD, чтобы изменения стенда в рабочем дереве не влияли:

```powershell
wsl -d Ubuntu-22.04 -- true
$env:YI_PARTS = '\\wsl.localhost\Ubuntu-22.04\home\gleb\yi-build-stage2\base-parts'
@'
import os, subprocess, sys, types
from unicorn import UC_HOOK_MEM_WRITE

p = "tools/usb-debug/reboot/test-usb-handoff.py"
m = types.ModuleType("handoff")
exec(compile(subprocess.check_output(["git", "show", "a3fc33d:" + p]),
             p, "exec"), vars(m))
sys.argv = [p, os.environ["YI_PARTS"]]
m.UsbBench.setUpClass()
x = m.UsbBench()
for last in (0, 1):
    for hw in (0, 1):
        x.setUp()
        x.word(0xe0003008, 0)
        x.word(m.BOSS + 0x5c, 1)  # select the claim's VIC +0x14 write
        x.word(0xa1a49658, last)  # previous VBUS sample
        x.word(0xa1a4965c, last)  # connection already handled
        x.word(0xa1a49560, last)  # quiescent connected branch if last == 1
        hits = []
        x.cpu.hook_add(UC_HOOK_MEM_WRITE,
                       lambda u, k, a, n, v, d: hits.append((a, v)),
                       begin=0xe0003010, end=0xe0003017)
        x.linux_claim()
        x.call(0x40020d4c, 4, 0, hw, stack=m.KSTACK)
        assert x.call(0x40020ad0, 4, stack=m.KSTACK) == x.call(0xa03cd260, 4) == 0
        assert [x.read(m.BOSS + i) for i in (0x20, 0x60, 0x80)] == [0, 16, 16]
        assert hits == [(0xe0003014, 16)] + ([(0xe0003010, 16)] if hw else [])
        assert x.call(0xa04b30d4, stop=0xa03bc320) == 100
        assert x.messages == ([] if last else [(m.CONNECT, 0, 0)])
        print("PASS", last, hw)
'@ | python -B -
```

**4/4.** Модель подменяет блокировки, физические операции и доставку событий.
Для второго состояния кроме старого VBUS задано, что подключение уже
учтено; это не перебор всех состояний RTOS. Загрузка/выгрузка UDC,
раскладка IRQ после реального старта/гибернации, энумерация, освобождение
тома и целостность карты не наблюдались. Ни камера, ни карта, ни физический
USB, ни загрузка модулей на хосте не использовались.
