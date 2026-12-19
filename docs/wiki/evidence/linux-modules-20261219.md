# Linux modules: измеренный manifest, 2026-12-19

Локальный источник WSL: `/home/gleb/yi-build-stage2/base-tree`, без перехода
по symlink и без выхода за filesystem (`find -xdev -type f -name '*.ko'`).
HEAD рабочего дерева на момент измерения `8dba8202c59399623f07a6a352f08ed375e1dce4`;
изменения других авторов не относятся к этому измерению. Рядом в
`base-parts/_part_rfs.a9s` повторно прочитан SHA-256
`43f69b3148b143bec882c3de4f2601be9f75a7b652f2e4ef07da4289a3efc1f7`.
Это идентичность локального файла раздела, не доказательство побайтной
идентичности каждого файла дерева ему, контейнеру или работающему устройству.
Другие идентичности и границы — [system map](../system-map.md).

## Независимая проверка

Переданный результат verifier `ses_d72228e0bffe9MyATBEFQGdDfb`: **PASS**,
это не новый авторский прогон. Использованы `find -xdev -type f -name '*.ko'`,
`stat`, SHA-256 и `modinfo -F` из kmod 29. Строк manifest — 36, уникальных
путей — 36, дубликатов — 0; файлов найдено 36, отсутствующих в любой из
двух сторон — 0, несовпадений полей — 0. Все 108 вызовов `modinfo` вернули
exit 0; пустых или отсутствующих значений `vermagic` — 3, `depends` — 16,
`description` — 11.

Для `scsi_mod.ko`, `sd_mod.ko`, `backlight.ko` независимый `modinfo -F
vermagic` вернул `stdout=''`, `stderr=''`, exit 0. Это не установление
причины и не доказательство совместимости или загрузимости. Verifier
также подтвердил 12 строк ограниченного grep: S50service 2, preload 1,
USB loader 8, usb_ether 1; проверено 10 ссылок, сломанных 0. Данные
относятся к локальным файлам, а не аппаратным наблюдениям.

## Команда и результат

В WSL Linux, только чтение; `modinfo` хоста читает файл, а не исполняет
ARM-код. Пробел в конце стандартной строки vermagic сохранён в выводе.

```bash
p=/home/gleb/yi-build-stage2/base-tree
find "$p" -xdev -type f -name '*.ko' -print0 | sort -z |
while IFS= read -r -d '' f; do
  printf '%s|%s|%s|' "${f#$p/}" "$(stat -c %s "$f")" "$(sha256sum "$f" | cut -d ' ' -f 1)"
  for k in vermagic depends description; do
    v=$(modinfo -F "$k" "$f" 2>/dev/null)
    test -n "$v" || v='<absent-or-empty>'
    printf '%s|' "$v"
  done
  printf '\n'
done
```

Формат ниже: относительный путь `|` байты `|` SHA-256 `|` vermagic `|`
depends `|` description. `<absent-or-empty>` означает пустой вывод команды:
поле отсутствует, пусто или чтение поля вернуло ошибку; это **не**
доказательство отсутствия зависимости или совместимости. При воспроизведении
проверяйте также exit status `modinfo`; эта команда его не сохранила.
Число записей: **36**.

```text
lib/modules/3.10.71/kernel/arch/arm/mach-ambarella/ambalink/ambafs/ambafs.ko|24016|ddfe30eac9d5c5e4fcbbc6e56cbce4ebe5bb252f53b02638021b629fe589fb7d|3.10.71 preempt mod_unload ARMv7 |<absent-or-empty>|<absent-or-empty>|
lib/modules/3.10.71/kernel/drivers/bluetooth/btsdio.ko|9088|03424264076a23f52a0ca69e8f1154f7f49277a0599b24eb37d35b74aab08194|3.10.71 preempt mod_unload ARMv7 |<absent-or-empty>|Generic Bluetooth SDIO driver ver 0.1|
lib/modules/3.10.71/kernel/drivers/bluetooth/hci_uart.ko|33912|372d32114adc59c670a150a7f291777adfecec54beeabc8cda5c9f53388367c4|3.10.71 preempt mod_unload ARMv7 |<absent-or-empty>|Bluetooth HCI UART driver ver 2.2|
lib/modules/3.10.71/kernel/drivers/hid/usbhid/usbhid.ko|35944|a87f6f4cc26e8bd884e119192629f5b07db7bc3aa03ff406b57d604da07ab2fb|3.10.71 preempt mod_unload ARMv7 |usbcore|USB HID core driver|
lib/modules/3.10.71/kernel/drivers/scsi/scsi_mod.ko|144552|cc508cbfba0aa24dde24a1181296315be4256b825aadad3560f86db754898134|<absent-or-empty>|<absent-or-empty>|SCSI core|
lib/modules/3.10.71/kernel/drivers/scsi/sd_mod.ko|45332|4d0ef7a827f3a63334523e79a12c899ac09007be677769f0f5de9b8979947215|<absent-or-empty>|<absent-or-empty>|SCSI disk (sd) driver|
lib/modules/3.10.71/kernel/drivers/usb/core/usbcore.ko|228832|e583876276ab669e5f9ab29892428ca7adf4477b9dbd5562be665fded02930a5|3.10.71 preempt mod_unload ARMv7 |usb-common|<absent-or-empty>|
lib/modules/3.10.71/kernel/drivers/usb/gadget/ambarella_udc.ko|32360|52fa226e897cbe7e454116220558841cb719215d936c9154ab3c35c27e629608|3.10.71 preempt mod_unload ARMv7 |udc-core,usb-common|Ambarella USB Device Controller Gadget|
lib/modules/3.10.71/kernel/drivers/usb/gadget/g_acm_ms.ko|44488|ae1baa7e0a65120c8ae9c95cdb2782cefbd0e29e4ff1350090585c0fb3c05fee|3.10.71 preempt mod_unload ARMv7 |libcomposite|Composite Gadget (ACM + MS)|
lib/modules/3.10.71/kernel/drivers/usb/gadget/g_ether.ko|313429|5bea41160c869d7d4e44a71a9de7e369f57551a6f1d740849171e0fdfc6cea0e|3.10.71 preempt mod_unload ARMv7 |libcomposite|RNDIS/Ethernet Gadget|
lib/modules/3.10.71/kernel/drivers/usb/gadget/g_mass_storage.ko|43980|7f7856015915a7303991e3ef50b28ca10382a2760dfecf816b53adb2f3e674dd|3.10.71 preempt mod_unload ARMv7 |libcomposite|Mass Storage Gadget|
lib/modules/3.10.71/kernel/drivers/usb/gadget/g_serial.ko|6948|9f3125f88e609dd117c0de347b02d9d7925a7222589d05f4c28a3082a64a7398|3.10.71 preempt mod_unload ARMv7 |libcomposite|Gadget Serial v2.4|
lib/modules/3.10.71/kernel/drivers/usb/gadget/libcomposite.ko|46332|5a2d95c55718297b144ff7f691ee0d51e77db901f6a17d7cf81ef10ee1add3f5|3.10.71 preempt mod_unload ARMv7 |udc-core,usb-common|<absent-or-empty>|
lib/modules/3.10.71/kernel/drivers/usb/gadget/u_serial.ko|18224|01c7823ac847cdd05a335cb1656d40e4faa9646ede5e1611e14897def822fd5a|3.10.71 preempt mod_unload ARMv7 |<absent-or-empty>|<absent-or-empty>|
lib/modules/3.10.71/kernel/drivers/usb/gadget/udc-core.ko|13168|a636d43493eae5f71a2efa7754103e9928faea765deba7e91cb465eb64a9ece3|3.10.71 preempt mod_unload ARMv7 |usb-common|UDC Framework|
lib/modules/3.10.71/kernel/drivers/usb/gadget/usb_f_acm.ko|10760|17ac9ae9e1d3bc39fa970b8b17325fc0c91ee6fb99356e4342a9422efc2e3006|3.10.71 preempt mod_unload ARMv7 |libcomposite,u_serial|<absent-or-empty>|
lib/modules/3.10.71/kernel/drivers/usb/gadget/usb_f_obex.ko|9052|66eb1e8a0378cee23985e9c1b06d189e33379365afc7c8ba14fcf42810cd51d3|3.10.71 preempt mod_unload ARMv7 |libcomposite,u_serial|<absent-or-empty>|
lib/modules/3.10.71/kernel/drivers/usb/gadget/usb_f_serial.ko|7168|114e7a5110d7ae730066c2d866693aeddbf50a71b6567a65ba4c38f196050d58|3.10.71 preempt mod_unload ARMv7 |libcomposite,u_serial|<absent-or-empty>|
lib/modules/3.10.71/kernel/drivers/usb/host/ehci-hcd.ko|82900|5fbed13f56a1bc1a9b0155bcb76c66fef1b94e98a2c6843b3551bb7f3b3a756a|3.10.71 preempt mod_unload ARMv7 |usbcore|USB 2.0 'Enhanced' Host Controller (EHCI) Driver|
lib/modules/3.10.71/kernel/drivers/usb/serial/usbserial.ko|47184|25050c9bf76283b1512466c9dba5ec2dac9f003901ba0173954f993e6f4778d3|3.10.71 preempt mod_unload ARMv7 |usbcore|USB Serial Driver core|
lib/modules/3.10.71/kernel/drivers/usb/storage/usb-storage.ko|78596|b8c0426d8725c1a959148cf23846bd6103c2e3ab8390c361614b362dc2401e28|3.10.71 preempt mod_unload ARMv7 |scsi_mod,usbcore|USB Mass Storage driver for Linux|
lib/modules/3.10.71/kernel/drivers/usb/usb-common.ko|3172|4ca59bc52da55c33ca76ba076b5beb85b6aa87f9bb8206a2b2f56ecfd9b0a7b5|3.10.71 preempt mod_unload ARMv7 |<absent-or-empty>|<absent-or-empty>|
lib/modules/3.10.71/kernel/drivers/video/ambarella/ambarella_fb.ko|16204|90fc104df70911ee026f4cb249f72bc3d2d6f0a76e50df7c2c1af97bc6c460a4|3.10.71 preempt mod_unload ARMv7 |sysimgblt,syscopyarea,sysfillrect|<absent-or-empty>|
lib/modules/3.10.71/kernel/drivers/video/backlight/backlight.ko|9432|bcc1fe3d3477504745a78df3bb0aac8010e27766115405a37ad01d58b5bd51c0|<absent-or-empty>|<absent-or-empty>|Backlight Lowlevel Control Abstraction|
lib/modules/3.10.71/kernel/drivers/video/console/bitblit.ko|6956|234aa2d1f2d9ae1c47303f4a746d4c1616e521907af06255cb60e385887b8fc4|3.10.71 preempt mod_unload ARMv7 |softcursor|Bit Blitting Operation|
lib/modules/3.10.71/kernel/drivers/video/console/fbcon.ko|50760|eaf068e38d3521b41b51a703b1a1cf22acd4a3e6def5bffdbc20e570e7774dd5|3.10.71 preempt mod_unload ARMv7 |bitblit|<absent-or-empty>|
lib/modules/3.10.71/kernel/drivers/video/console/softcursor.ko|3576|bc9fc622517017c44a00e749c9aee803d017fa0ca363abd693f79be8be6bd57d|3.10.71 preempt mod_unload ARMv7 |<absent-or-empty>|Generic software cursor|
lib/modules/3.10.71/kernel/drivers/video/fb_sys_fops.ko|2668|f179f7f3789aafcc035958c6befbd79a8aadda263ecd52e9663272a7e2e0d8b7|3.10.71 preempt mod_unload ARMv7 |<absent-or-empty>|Generic file read (fb in system RAM)|
lib/modules/3.10.71/kernel/drivers/video/syscopyarea.ko|6144|899f3791711c333ad583060dfc7c33162ae454aec0a0203db744521f69ec7017|3.10.71 preempt mod_unload ARMv7 |<absent-or-empty>|Generic copyarea (sys-to-sys)|
lib/modules/3.10.71/kernel/drivers/video/sysfillrect.ko|8580|858ca7b1ff3ec8d071148398f549aa0bd5aaf23f851718d9108cecc71fe7f5d7|3.10.71 preempt mod_unload ARMv7 |<absent-or-empty>|Generic fill rectangle (sys-to-sys)|
lib/modules/3.10.71/kernel/drivers/video/sysimgblt.ko|4844|cd88f8bbfba058f7e9145361d2bf142506596a62423c6c0e6f9147279461b9d0|3.10.71 preempt mod_unload ARMv7 |<absent-or-empty>|1-bit/8-bit to 1-32 bit color expansion (sys-to-sys)|
lib/modules/3.10.71/kernel/net/bluetooth/bnep/bnep.ko|23292|526e4b8ba2e57c5e39cef1a78ca2aca0b0f2c58504ba2034c0423eff889051cd|3.10.71 preempt mod_unload ARMv7 |<absent-or-empty>|Bluetooth BNEP ver 1.3|
lib/modules/3.10.71/kernel/net/bluetooth/rfcomm/rfcomm.ko|77448|e29ab4afcc1d59eff37237ed557c55670dfa50a69b9de13321f150aeb1859500|3.10.71 preempt mod_unload ARMv7 |<absent-or-empty>|Bluetooth RFCOMM ver 1.11|
lib/modules/3.10.71/kernel/net/mac80211/mac80211.ko|331280|a317fca489e05b8fc06b186e271eceb850f5fdaf0d7e53de2a7103ac9f8f725b|3.10.71 preempt mod_unload ARMv7 |cfg80211|IEEE 802.11 subsystem|
lib/modules/3.10.71/kernel/net/wireless/cfg80211.ko|248320|16c7f91f89285c030c884c771722ae331ad2d6c86f3dd6ea99f5ae06f313d797|3.10.71 preempt mod_unload ARMv7 |<absent-or-empty>|wireless configuration support|
usr/local/bcmdhd/bcmdhd.ko|1174132|89ccb174d075c09eb79bd52badbf33b8d995b57bdfcb83cb17de65bfd78dc192|3.10.71 preempt mod_unload ARMv7 |cfg80211|<absent-or-empty>|
```

`readelf -h` отдельно по `scsi_mod.ko`, `sd_mod.ko`, `backlight.ko` и
`ambarella_udc.ko` выдал для каждого `ELF32`, little endian, `REL`,
`Machine: ARM`, `Flags: 0x5000000, Version5 EABI`. Это четыре файла, не
вывод о всех 36. `modinfo` первых трёх показывает другие поля, но
`vermagic` не выведен. Причина отсутствия поля и загрузимость неизвестны.

Проверка скриптов:

```bash
grep -nE '(^|[^#])(insmod|modprobe)' \
  "$p"/etc/init.d/S* "$p"/usr/local/share/script/{preload.sh,bt_preload.sh,insert_usb_modules.sh,usb_ether.sh,wifi_start.sh} 2>/dev/null
```

Фактические непустые строки: `S50service:18,20` — два альтернативных пути
`ambafs.ko`; `preload.sh:4` — `modprobe cfg80211`;
`insert_usb_modules.sh:16,19,22,25,28,31,34,37` — соответственно
`usb-common`, `usbcore`, `ehci-hcd`, `ohci-hcd`, `udc-core`,
`ambarella_udc`, `configfs`, `libcomposite`; `usb_ether.sh:47` —
`modprobe g_ether`. `ohci-hcd.ko` и `configfs.ko` не встречаются в данном
manifest, что не исключает встроенной реализации. Это ограниченный список
выбранных файлов, не исчерпывающий поиск всех путей загрузки.
