# 19д — видит ли Linux извлечение носителя в Files

**В поставляемом Linux `Z16V13L` / psolyca `v1.10.52` не найдено
положительного подтверждения, что Windows и RTOS закончили доступ к карте
после программного извлечения в Files.** Ни `No Media`, ни отсутствие
файловых событий, ни успешный `umount` не дают разрешения на переключение.
Ниже — офлайн-сверка `base-tree` и `base-parts` из [базового образа](build.md)
поверх `a3fc33d`; исходные скрипты по ссылкам сверены с распаковкой.

## Что именно подтверждают штатные каналы

- **Ответ на файловый запрос Linux.** [`S50service`](../1.10.9/etc/init.d/S50service#L15-L27)
  монтирует `ambafs c:` на `/tmp/SD0`, отдельно `c:/dcim` на `/tmp/DCIM`,
  затем делает bind-монтирования. Это `mount_nodev`, не Linux-блоковое
  устройство карты. В `ambafs.ko` (ELF32 ARM EABI5 LE, `vermagic=3.10.71
  preempt mod_unload ARMv7`, `depends=` пусто) канал `aipc_vfs` использует
  встроенный экспорт `rpmsg_send_offchannel_raw` (`0x402f3824` в Linux).
  `ambafs_rpmsg_exec` (`.text+0x277c`) отправляет запрос и ждёт
  `wait_for_completion` на `+0x2844` без таймаута; `rpmsg_vfs_recv`
  (`+0x2754`) вызывает callback по переданному в `msg+4` контексту.
  `exec_cb` (`+0x2418`) копирует ответ и завершает **этот** запрос.
  `ambafs_file_release` (`+0x9d8`) может дождаться локальной записи страниц,
  затем посылает close для одного дескриптора (код `5`), но возвращает
  `0`; `ambafs_file_fsync` (`+0x988`) сразу возвращает `0`. `ambafs_umount`
  (`+0x0`) вызывает `generic_shutdown_super` и `kfree`, без отдельного RPC
  сброса всего тома или останова MSC. `sync`/`drop_caches` перед
  [гибернацией](../1.10.9/usr/local/share/script/ambernation.sh#L6-L9)
  такой гарантии не добавляют.
- **Наблюдение за файлами RTOS.** В образе есть
  [`ambafs_notify_test`](../1.10.9/usr/bin/ambafs_notify_test); он не
  запущен штатным init. На `0x105dc…0x10614` он ставит наблюдение на
  `/tmp/SD0/DCIM` (`0x804`: `OPEN`/`CLOSE_WRITE`) и `/tmp/SD0/usb_save`
  (`0x800`: `OPEN`). Это не Linux `inotify`: блочные запросы Windows к MSC
  не проходят через Linux VFS. ELF32 ARM hard-float `libambafs_notify.so`
  берёт соответствие путей из `/proc/mounts`;
  `ambafs_notify_init` (`0xbf8`) создаёт клиент RTOS `0x1000000a` v1.
  `Ctrl`, `AddWatch`, `GetEvent` (`0x15b4`, `0x15f0`, `0x1630`) —
  процедуры `1/2/3` через экспорты `libambaipc.so`, который указан в
  `DT_NEEDED` теста, но не библиотеки наблюдения. Запрос наблюдения
  передаёт `{handle, mask, path_len, path[]}`, ответ `GetEvent` читается
  как `{watch, mask, len, name[]}` (по три 32-битных поля перед строкой).
  В целевой `libcrc.so` есть `0x1000000a` (`0xfa62c8ce`), но его нет
  в обеих таблицах RPC CRC целевого RTOS (`0xa0821598`, `0xa08215cc`),
  и соответствующую регистрацию сервиса в этом RTOS не нашли.
  Наличие Linux-клиента не доказывает даже работоспособность наблюдения.
  При рабочем сервисе `CLOSE_WRITE` всё равно означает событие файла
  по наблюдаемому пути, а не дренирование блочных запросов Windows или
  завершение всех записей RTOS. Тишина не является подтверждением.
- **Общий AmbaLink EventNotify.** [`S50service`](../1.10.9/etc/init.d/S50service#L41-L57)
  запускает `AmbaEventNotifyDaemon`, не `RecvFromRTOS`. RTOS
  `AmpNetEventNotifier_SendNotify` (`0xa0478670 → 0xa0478470`) может
  передать `{event, len, data[512]}` через Linux RPC `0x20000009` v1;
  демон (`0x10da0`) пересылает `8+len` байт локальным подписчикам, не ждёт
  окончания доступа к карте. [`RecvFromRTOS`](../1.10.9/usr/bin/RecvFromRTOS)
  (callback `0x1096c`) печатает для ID `1–5`: Card Inserted, Card Removed,
  Card Formatted, File Created, File Deleted; остальное печатает как
  неизвестный ID. Это декодер сообщений, не свидетельство их генерации
  на конкретном переходе. Не найден ни специальный ответ о завершении
  Files, ни его штатный получатель; `SendToRTOS` такого запроса не знает.

## Три разных перехода

| Переход | Что установлено |
|---|---|
| Извлечение носителя в **Files**, USB остаётся подключён | В [стенде 19д](usb-handoff.md#19д-извлечение-носителя-и-остановка-files) SCSI START STOP UNIT для извлечения (`0xa04bf008`, `0xa04bf074…88`) ставит флаг LUN `+0x34` и передаёт успешный CSW по USB (`0xa04bc6f8`). Следующий TEST UNIT READY даёт `02 3a 00`, класс MSC остаётся зарегистрированным. В этом обработчике нет файлового RPC, ожидания сброса тома или уведомления Linux. Это наблюдение о готовности LUN, не подтверждение состояния кешей Windows/RTOS. Фактическая последовательность SCSI от Windows в 19д не записывалась. |
| **Отключение USB** | RTOS callback `0xa022efcc` ставит внутреннее `REMOVE` (`0xe1000000`); это другой [путь остановки MSC](usb-handoff.md#19г-удержание-vbus-без-записи-настроек), не EventNotify `Card Removed`. Горячие события [`mdev`](../1.10.9/etc/init.d/S10mdev#L8-L10) относятся к устройствам самого Linux. Отсутствие USB-устройства на ПК сообщает о разрыве транспорта, но не подтверждает, что запись завершилась до разрыва. |
| **Извлечение microSD**, событие SD-стека RTOS | Путь `Monitor_SdTask` (`0xa0204848`, ветка `SD ejected` на `0xa02048b8`) вызывает цепочку SD-callback; `SDCardHandleExecClient` (`0xa03c8510`, ветка `0xa03c85e4`) посылает `util_svc` (`0x20000001` v1, процедура 2) команду `sd_script.sh umount /tmp/SD0`. Здесь нулевой таймаут **и нет буфера ответа** (`0xa03c91d0…0xa03c9204`; пропуск ожидания на `0xa03c5058…0xa03c5060`). Даже ответ, который формирует `util_svc` (`AmbaRpcProg_Util_Exec2_Svc`, `0x10e0c`), относится к `system()`. [Скрипт](../1.10.9/usr/local/share/script/sd_script.sh#L8-L19) действует на одну точку монтирования, не снимает отдельный `/tmp/DCIM` или bind-точки и не ждёт Windows. В целевом DTB `sdmmc0` отключён; `sdmmc1` использует `gclk_sdio`. Linux hotplug не заменяет это уведомление RTOS. |

Для допуска нужна **отдельная проверяемая квитанция** о завершении
доступа Windows, завершении запросов и сбросе данных на стороне RTOS, а
также запрет нового доступа до передачи. Успех AmbaFS, `No Media` или
таймаут не устраняют гонку с новым запросом. При неизвестном
результате не начинать переключение.

## Воспроизведение офлайн

Из каталога с распакованными `base-tree` и `base-parts`. Адреса выше —
VMA ELF для программ, смещения `.text` для `.ko`; база raw RTOS —
`0xa0100000`, raw Linux — `0x40008000`. Дизассемблирование здесь проверено
Capstone 5.0.6/pyelftools 0.32; эквивалентные команды с ARM binutils:

```bash
amb=$(find base-tree/lib/modules -name ambafs.ko)
rt=base-parts/_part_lrtos.a9s
d=arm-linux-gnueabihf-objdump
sha256sum "$rt" base-parts/_part_{lnx,fdt}.a9s "$amb" \
  base-tree/usr/lib/lib{ambafs_notify,crc,crc_priv}.so
readelf -h -A -p .modinfo -rW "$amb"
"$d" -dr "$amb" | grep -A19 -E '<(ambafs_(umount|file_fsync|file_release)|rpmsg_vfs_recv|exec_cb)>:'
xxd -g4 -s 0x4ea810 -l 8 base-parts/_part_lnx.a9s   # пара экспорт/имя rpmsg_send_offchannel_raw
for f in usr/lib/libambafs_notify.so usr/lib/libambaipc.so \
    usr/bin/ambafs_notify_test usr/bin/RecvFromRTOS usr/bin/AmbaEventNotifyDaemon \
    usr/bin/util_svc; do
  readelf -h -A -dWs "base-tree/$f"
  "$d" -d "base-tree/$f"
done
readelf -x .data base-tree/usr/lib/libcrc{,_priv}.so
xxd -g4 -s 0x721598 -l 144 "$rt"   # два блока: count, prog_id[count], crc[count]
disrt() { "$d" -D -b binary -m arm --adjust-vma=0xa0100000 \
  --start-address="$1" --stop-address="$2" "$rt"; }
disrt 0xa04bf008 0xa04bf0ac
disrt 0xa022efcc 0xa022efec
disrt 0xa0204848 0xa02048d4
disrt 0xa03c8510 0xa03c86d8
disrt 0xa03c91d0 0xa03c9210
disrt 0xa03c5048 0xa03c510c
disrt 0xa0478470 0xa0478534
dtc -I dtb -O dts base-parts/_part_fdt.a9s | grep -A13 -E 'sdmmc[01]@'
grep -rInE 'RecvFromRTOS|ambafs_notify_test|AmbaEventNotifyDaemon|sd_script' \
  base-tree/etc base-tree/usr/local/share/script
```

Камера, карта и реальный USB не использованы; программы образа не запускались.
