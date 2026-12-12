# 19е — ранний Linux, карта и восстановление

**Z16V13L, psolyca v1.10.52: штатного согласования выбора USB с microSD
до первого RTOS CONNECT и до изменения PHY не найдено.** На полной загрузке
Linux встроенный драйвер может писать PHY **до PID 1**, при восстановлении
он может записать сохранённые значения **до возврата в shell**. Ни то ни
другое не означает захват UDC или освобождение карты. `bootcmd.sh` —
поздняя однократная проверка, не условие запуска Linux или RTOS Files.

## Полная загрузка: от ядра до первого чтения файлов с карты

1. **Образ и PHY.** RTOS worker `0xa03cec94` сначала пробует путь
   восстановления, а на ветке полной загрузки составляет DTB (`0xa03ced70`)
   и загружает раздел `4` (`0xa03cedf0…0xa03cee08` — NAND; есть
   альтернативная ветка `0xa03ced94…ac`, зависящая от `0xa14453ac`).
   Строка `root=/dev/mtdblock5 rootfstype=squashfs …` (`0xa06f22a4`)
   задаётся на `0xa0295c38`; `0xa03cd86c` использует её при подготовке DTB
   (`/chosen/bootargs`), а не как файл с `c:`. В поставляемом DTB
   `sdmmc0` отключён, `sdmmc1` — `gclk_sdio`. Здесь и далее речь о штатном
   пути, не о произвольных загрузочных параметрах.
2. **Первая запись PHY не из USB-скрипта.** В конфигурации целевого ядра
   `CONFIG_USB_AMBARELLA_PHY=y`, а `CONFIG_USB_AMBARELLA=m`,
   `CONFIG_USB_GADGET=m`, `CONFIG_USB_EHCI_HCD=m`. Initcall по `0x405492a8`
   регистрирует `ambarella_phy_module_init` (`0x4053bd2c`); драйвер
   по `0x40574ee4` сопоставляется с `ambarella,usbphy` в DTB. У
   `usbphy@70170050` задано `amb,host-phy-num = <2>`; если probe успешно
   получает ресурсы, `ambarella_phy_probe` (`0x402b1414`) пишет, в частности,
   второй и третий регистровые ресурсы на `0x402b1648`, `0x402b1664`,
   `0x402b16b0`, не проверяя договорённость с RTOS. Свойства
   `amb,owner-invert` и `amb,owner-mask`, которые читает драйвер на
   `0x402b154c…84`, в поставляемом узле отсутствуют; эти ветки управляют
   регистром PHY, не читают бит IRQ 4 в BOSS. `kernel_init_freeable`
   проходит initcalls до `kernel_init` → `exec /sbin/init`
   (`0x40526c30…54`, `0x403fb900`, `0x403fb9b4…d0`). Это порядок на стороне
   Linux, а не измеренный порядок двух ОС. Сам probe PHY не регистрирует
   gadget и не передаёт IRQ 4.
3. **Доступ к файловой службе RTOS раньше исполнения файлов с карты.**
   BusyBox init читает [`inittab`](../1.10.9/etc/inittab#L16), `mount -a`
   по [`fstab`](../1.10.9/etc/fstab) не монтирует карту. В обычной
   синхронной цепочке [`rcS`](../1.10.9/etc/init.d/rcS#L7) первый запрос пути `c:` —
   [`S50service:24`](../1.10.9/etc/init.d/S50service#L23), затем отдельно
   `c:/dcim`. `ambafs_mount` (`ambafs.ko .text+0x11c`) посылает операцию
   `0x0d` через `ambafs_rpmsg_exec` (`+0x1b8`), проверяет байт ответа и
   только затем вызывает `mount_nodev` (`+0x1dc`). То есть это RPC к RTOS,
   не сырой доступ Linux к microSD. `wait_for_completion` на `+0x2844`
   не имеет таймаута; ответ ещё не говорит, что MSC не использует карту.
   При отказе, который вернулся в shell, `S50service` не останавливает `rcS`.
   Цикл [`S50service:79–83`](../1.10.9/etc/init.d/S50service#L78) не является
   ожиданием готовности: сравнивает **текст** `mount | grep SD0` с числом.
   На целевом ARM BusyBox и с пустым ответом, и со строкой монтирования —
   ошибка `unknown operand`, `fWaiting=0`.
4. **Чтение мода — условное.** После `S50service` идут `S51hibernation`,
   `S51pref` (читает внутренний `a:`/`FL0`), `S60postservice`,
   [`S99bootdone`](../1.10.9/etc/init.d/S99bootdone#L8) и
   [`S99postboot`](../1.10.9/etc/init.d/S99postboot#L3). Только последний
   делает `-e /tmp/SD0/bootcmd.sh`, при наличии копирует его в `/tmp` и
   запускает; нет повторной проверки при позднем монтировании. Есть
   отдельный условный горячий путь: `Monitor_SdTask` на `0xa02048a8…b0`
   передаёт `(2,1)` в список callback; `SDCardHandleExecClient`
   (`0xa03c8510`, ветка `0xa03c863c…86ac`) запрашивает
   [`sd_script.sh mount /tmp/SD0 c: ambafs`](../1.10.9/usr/local/share/script/sd_script.sh#L8)
   через Util `0x20000001` v1, процедуру 2, без ожидания ответа. Скрипт не
   вызывает `S99postboot`. Другой файл карты, `wifi.conf`, читается при
   **вызове** [`wifi_start.sh`](../1.10.9/usr/local/share/script/wifi_start.sh#L34),
   а не как чтение политики из `rcS`; возможны отдельные вызовы, в том числе
   через [`mdev` для USB `wlan0`](../1.10.9/usr/local/share/script/wifi_mdev_action.sh#L19).
   `ETHER_MODE=yes` в этом пути вызывает `usb_ether.sh`, который пишет
   `device` в PHY до `modprobe`, без подтверждения RTOS.

## Гибернация: какой кусок init повторяется

| Условие | Что следует из целевого кода |
|---|---|
| Полная загрузка дошла до `S51hibernation` | Это ссылка на [`ambernation.sh`](../1.10.9/usr/local/share/script/ambernation.sh): `sync`, `drop_caches`, запись `disk` в `/sys/power/state`, затем RTC. `state_store` (`0x4005c210…38`) распознаёт `disk` и вызывает `hibernate` (`0x4005e5f0`). Снимок (`hibernation_snapshot`, `0x4005dbac`) берётся **внутри** записи, после `S50service`, но до `S51pref` и `S99*`. Ошибка записи, вернувшаяся в shell, не прерывает скрипт (`set -e` нет); выход из скрипта не доказывает восстановление. |
| Восстановлен именно этот снимок после выключения/сброса | В целевом RTOS `0xa03ced14` вызывает восстановление, а при успехе `0xa03ced20` печатает `Hibernation image loaded!!` и на `0xa03ced38` сигналит BOSS. Это не выбор USB. Читается раздел `6` (`LINUX_HIBER_IMG`, таблица `0xa05acda8`, запрос в `0xa03c5d00…7c`), проверяются magic/границы (`0xa03c5730`) и восстанавливаются страницы; NAND-путь и условные SD-секторные ветки в RTOS — не чтение `bootcmd.sh` или `wifi.conf` с `ambafs c:`. В Linux сохранение и возврат ARM-контекста видны в `swsusp_arch_suspend` / `swsusp_arch_restore_cpu` (`0x402f4ed8` / `0x402f4f34`): возвращаются сохранённые SP/LR, `r0=0`. При успешном продолжении снимка PID 1 и `rcS` не создаются заново, `S10…S50` не повторяются, RTC и последующие `S51pref`, `S60`, `S99*` исполняются из сохранённой точки. `S99postboot` ещё раз проверяет текущую доступность файла, **не** получает гарантию рабочего `c:` из сохранённого состояния mount. |
| Есть сохранённая RAM, а не восстановление раздела | RTOS worker отдельно проверяет маркер сохранённого контекста (`0xa03ced08 → 0xa04a1e24`, ветка `0xa03ced60`, аргумент `3` у `0xa03c7764`). Это не запуск `rcS` заново. В общем случае resume продолжает **ту точку**, где процессы были заморожены: если suspend был после `S99postboot`, `bootcmd.sh` сам по себе не повторится. При отказе восстановления с переходом на полную загрузку init идёт с начала. Сам факт перезапуска или появления Files не различает эти ветки. |

`hiber_prepare`, `hiber_enter`, `hiber_exit` (`0x40020558`, `0x400205f0`,
`0x40020660`) — сообщения **LinkCtrl** с кодами 0/1/2 для восстановления,
не подтверждение USB-передачи. На ветке успешного PM restore Linux
`platform_pm_restore` (`0x4026fa04`) использует legacy callback драйвера:
`ambarella_phy_suspend` сохраняет два слова (`phy+0x7c/+0x80`), а
`ambarella_phy_resume` записывает их обратно (`0x402b0fb0`, `0x402b0fbc`)
без проверки RTOS/IRQ. В Unicorn через `platform_pm_freeze/restore`,
с подменённым `dev_get_drvdata` и памятью вместо регистров, обе записи
подтверждены. Если UDC был загружен **в** восстановленном состоянии, его
[resume](usb-linux-release.md#отказ-выгрузка-и-явный-возврат-irq--разные-операции)
тоже может вызвать PHY init и сброс; для штатного снимка у `S51` загрузка
UDC из синхронного init до снимка не предусмотрена. Состояние RTOS,
реальных регистров и карты не выводится из снимка Linux.

**Граница гарантии.** На RTOS настройки из внутреннего раздела читаются
до запуска VBUS; [инициализация USB](usb-handoff.md#результаты-armunicorn-19г)
может вернуть IRQ 4 RTOS ещё до первого опроса. [CONNECT может опередить
`autoexec.ash`](usb-boot-order.md#как-связаны-события), а `boot_done` только
уведомляет RTOS и посылается до `bootcmd.sh`. Ни `boot_done`, ни PM/RPC,
ни смонтированный `c:`, ни снимок IRQ не дают совместного выбора и
удержания PHY, UDC, IRQ и карты. Для будущего образа это означает
проверять обе ветки **до** PHY init/restore и RTOS VBUS, включая
совместимость/отказ старого снимка. Не начинать переключение, если
разрешение на него не подтверждено; скрипт с карты этого не исправляет.

## Офлайн-сверка

HEAD `a3fc33d`; вывод по `base-tree`/`base-parts`, не по SDK.
Тексты по ссылкам сверены с распаковкой без различий после нормализации
CRLF. SHA-256 ядра/RTOS/DTB — [19г](usb-linux-release.md#воспроизведение-офлайн);
`ambafs.ko`: `ddfe30eac9d5c5e4fcbbc6e56cbce4ebe5bb252f53b02638021b629fe589fb7d`.
ABI: ELF32 LE ARM EABI5/v7, `vermagic=3.10.71 preempt mod_unload ARMv7`,
`depends=` пусто (как в `modules.dep`); импорты `mount_nodev`,
`register_rpmsg_driver`, `rpmsg_send_offchannel_raw` разрешаются целевыми
экспортами (`0x404f1a20`, `0x404f2698`, `0x404f2810`).

Готовые [стенды для проверки PHY и init](usb-early-choice.md#как-повторить)
используют два раздела и распакованный rootfs. Для дополнительной сверки
в WSL из `~/yi-build-stage2` задать `QEMU_ARM` как путь к `qemu-arm-static`,
если его нет в `PATH`. Монтирование и загрузка модулей не требуются:

```bash
cd ~/yi-build-stage2
sha256sum base-parts/_part_{lnx,lrtos,fdt}.a9s
a=$(find base-tree/lib/modules -name ambafs.ko)
sha256sum "$a"; readelf -h -A -p .modinfo -rW "$a"
readlink base-tree/etc/init.d/S51hibernation
printf '%s\n' base-tree/etc/init.d/S??*
# При наличии dtc; иначе разбор тех же FDT-узлов как бинарных свойств.
dtc -I dtb -O dts base-parts/_part_fdt.a9s |
  grep -A13 -E '(chosen|usbphy@|udc@|sdmmc[01]@)'
python3 -B -c 'from pathlib import Path; import gzip; b=Path("base-parts/_part_lnx.a9s").read_bytes(); p=b.index(b"IKCFG_ST")+8; print(gzip.decompress(b[p:b.index(b"IKCFG_ED",p)]).decode())' |
  grep -E '^CONFIG_(HIBERNATION|USB_(AMBARELLA(_PHY)?|GADGET|EHCI_HCD))='

q=${QEMU_ARM:-qemu-arm-static}
loop=$(sed -n '79,83p' base-tree/etc/init.d/S50service)
for row in '' 'c: on /tmp/SD0 type ambafs (rw)' \
    'c: on /tmp/SD0 type ambafs (rw)\nc: on /tmp/fuse_d type ambafs (rw)'; do
  ROW=$row "$q" -L "$PWD/base-tree" base-tree/bin/busybox sh -c \
    'mount() { printf "%b\n" "$ROW"; }; sleep() { :; }; '"$loop"'; echo "wait=$fWaiting"'
done
```

Для дополнительной сверки адресов использовался локальный вспомогательный
`inspect_arm19.py` с Capstone 5.0.6 (в репозиторий не входит). Те же
диапазоны можно проверить любым дизассемблером ARM LE:

```powershell
$p = 'F:\TEMP\opencode\yi-handoff-19b-libs'
$env:PYTHONPATH = $p
python -B "$p\inspect_arm19.py" linux 4053bd2c-4053bd38 402b1600-402b16b8 4026fa04-4026fa48 402b0f6c-402b0fc8 4005c210-4005c23c 402f4ed8-402f4f60
python -B "$p\inspect_arm19.py" a03cec94-a03cee40 a03c5d00-a03c5d80 a03c8510-a03c86d8 xa060d78c xa06f22a4
```

Базы VA: Linux `0x40008000`, RTOS `0xa0100000`; имена Linux сверены по
встроенному kallsyms (адреса `0x40432680`, число `0x4044e420`, имена
`0x4044e430`, токены/индекс `0x40499ab0/0x40499e50`). Для повтора проверки
PHY в Unicorn: `dev+0x44 = 0x40574ef8` (встроенный `device_driver`),
подменить `0x4026d2c8` возвратом указателя `phy`, задать два адреса
памяти в `phy+0x54/+0x5c`. Вызвать freeze (`0x4026f920`) с `r0=dev`,
изменить оба слова памяти и вызвать restore (`0x4026fa04`) с тем же `r0`;
ожидаются две записи прежних слов, сохранённых freeze. Не запускались
полный boot/resume, реальные RPC, камера, карта или физический USB.
