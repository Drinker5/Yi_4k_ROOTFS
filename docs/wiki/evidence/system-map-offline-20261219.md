# System map: ограниченный протокол чтения, 2026-12-19

Рабочее дерево `c45efeb8134984ac2278b53d944f5f2fd41eda0f` с ранее
существовавшими посторонними изменениями; это не наблюдение камеры. Файлы
прочитаны в Windows PowerShell, без запуска бинарников и без сборки.

Команда для четырёх разделов: `Get-Item` для `Length` и
`Get-FileHash -Algorithm SHA256` для каждого файла из
`\\wsl.localhost\Ubuntu-22.04\home\gleb\yi-build-stage2\base-parts`:

```text
_part_lnx.a9s   5762864  d2a56ebe33f42866466b37b4a8ac29cf79a5c60c035ea776c431567ddeec1f7f
_part_lrtos.a9s 7491432  c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141
_part_fdt.a9s     11088  3c0ecea9d98f0f60051811bbf58a41ab049f73335b53eafb70cedf9a28454e9f
_part_rfs.a9s  28516352  43f69b3148b143bec882c3de4f2601be9f75a7b652f2e4ef07da4289a3efc1f7
```

Для путей рабочего дерева тем же `Get-FileHash`:

```text
1.10.9/etc/inittab 13385936d0993042804c310ed91b6fb3320c0593d741d80c7e6ca0018a8a2702
1.10.9/etc/init.d/rcS a25f044731a758e83e72c5e557de58f332e491d695444fcb26998e448b3280be
1.10.9/etc/init.d/S50service 15411b2215389e560b7282cfeb22598793ab09b9125808291f8d92b4d53966f6
1.10.9/usr/local/share/script/usb_ether.sh 3878ee9cefdb260700a083d2717567fc915dda73dd7461180712d4dfbddb0a1c
1.10.9/lib/modules/3.10.71/kernel/drivers/usb/gadget/ambarella_udc.ko 52fa226e897cbe7e454116220558841cb719215d936c9154ab3c35c27e629608
```

`Get-ChildItem 1.10.9/etc/init.d` вернул: `nfsroot.sh`, `rcK`, `rcS`,
`S10mdev`, `S20urandom`, `S30dbus`, `S30rpcbind`, `S40network`,
`S50service`, `S51hibernation`, `S51pref`, `S60postservice`,
`S99bootdone`, `S99postboot`. Имена не доказывают успешный запуск служб.
Исходные файлы `inittab`, `rcS`, `S50service` также прочитаны.
Хеши подтверждают идентичность конкретных локальных файлов, не их загрузку
на устройстве и не идентичность всего рабочего дерева с SquashFS.

## Дополнение 2026-12-19: inventory извлечённого base-tree

Независимый verifier заметил ошибочный лишний `f` в ранее опубликованной
строке SHA-256 RFS выше. Она исправлена, а повторный `Get-FileHash` дал:

**Статус: RESOLVED, не pending.** Исторический FAIL относился к лишнему
`f` в RFS SHA-256 и ошибочному якорю ссылки на hardware. По переданному
независимому PASS `ses_d72228e0bffe9MyATBEFQGdDfb` подтверждены исправленные
размер и хеш RFS, наличие `../hardware.md` и повторные counts ниже;
предыдущий независимый PASS подтвердил SHA-256 остальных трёх разделов
и пяти файлов rootfs. Повтор порядка `LC_ALL=C` — раскрытие glob, а не
исполнение init. Все результаты относятся к локальным файлам, не к
идентичности или состоянию устройства.

```text
size=28516352 sha256=43f69b3148b143bec882c3de4f2601be9f75a7b652f2e4ef07da4289a3efc1f7 length=64
```

Источник inventory: `/home/gleb/yi-build-stage2/base-tree` в WSL.
Это локальное извлечённое дерево, не live rootfs и не доказанное
побайтовое соответствие каждому файлу SquashFS. `find` не следует symlink,
`-xdev` исключает другие filesystem. Исполняемость — наличие любого бита
`x`, не гарантия исполнимости для конкретного пользователя или архитектуры.
Счётчик shebang — регулярные файлы с совпадением начала строки `#!`, не
исчерпывающий список shell-скриптов.

Выполненные команды (WSL `bash`, только чтение; `p` — указанный путь):

```bash
p=/home/gleb/yi-build-stage2/base-tree
printf "regular "; find "$p" -xdev -type f -printf . | wc -c
printf "symlinks "; find "$p" -xdev -type l -printf . | wc -c
printf "dirs "; find "$p" -xdev -type d -printf . | wc -c
printf "exec_mode_any "; find "$p" -xdev -type f -perm /111 -printf . | wc -c
printf "regular_ko "; find "$p" -xdev -type f -name '*.ko' -printf . | wc -c
printf "regular_shebang "; find "$p" -xdev -type f -exec grep -Il '^#!' {} + | wc -l
printf "init_S_regular "; find "$p/etc/init.d" -maxdepth 1 -name 'S??*' -type f -printf . | wc -c
printf "init_S_symlink "; find "$p/etc/init.d" -maxdepth 1 -name 'S??*' -type l -printf . | wc -c
find "$p" -xdev \( -type b -o -type c \) -printf '%y %P\n'
find /home/gleb/yi-build-stage2/base-parts -maxdepth 1 -type f -name '_part_*.a9s' -printf '%f %s\n' | sort
```

Фактический вывод:

```text
regular 1191
symlinks 832
dirs 144
exec_mode_any 357
regular_ko 36
regular_shebang 137
init_S_regular 10
init_S_symlink 1
c dev/null
c dev/console
_part_bld.a9s 55676
_part_bst.a9s 4096
_part_dsp.a9s 4038656
_part_fdt.a9s 11088
_part_fw_up.a9s 362272
_part_lnx.a9s 5762864
_part_lrtos.a9s 7491432
_part_rfs.a9s 28516352
_part_romfs.a9s 12943360
```

Последний список устанавливает только наличие и размер локальных файлов
разделов; их содержимое, CRC и доступность запущенной системе им не проверены.
Попытка сгруппировать модули через `sed` завершилась ошибкой
`sed: -e expression #1, char 24: unterminated 's' command`; результат
этой группировки не используется. Полный список можно получить командой
`find "$p" -xdev -type f -name '*.ko' -printf '%P\n' | sort`.

`ls -l "$p/etc/init.d"` и `LC_ALL=C` при раскрытии
`"$p"/etc/init.d/S??*` дали порядок:

```text
S10mdev S20urandom S30dbus S30rpcbind S40network S50service
S51hibernation S51pref S60postservice S99bootdone S99postboot
```

`S51hibernation` — абсолютная ссылка на
`/usr/local/share/script/ambernation.sh`; прямое `cat` по пути внутри
`base-tree` на хосте вернуло `No such file or directory`, поскольку абсолютная
ссылка разрешается относительно корня хоста. Отдельная проверка файла
`"$p/usr/local/share/script/ambernation.sh"` показала обычный исполняемый
файл, 194 байта; его содержимое прочитано. В целевом rootfs абсолютная
ссылка разрешается относительно целевого `/`, если оно смонтировано так.

Отдельная команда `sha256sum` по трём файлам base-tree и нормализованное
сравнение с рабочим `1.10.9` дали:

```text
base-tree/etc/inittab 0aa282933c06f9f5a3dc7abbb549ead8dcce553bd2cdc834c6f3ffbdfd40e222
base-tree/etc/init.d/rcS 78c40f54f0dc04a6c17706c495ddc9053d9ad408af7d01838affcbbf38b1d280
base-tree/etc/init.d/S50service 0dd298cfc873e34b7aab99903e9777ee35ec8607c45cbbfb6a1d989ebc6d661f
etc/inittab base_bytes 1100 repo_bytes 1141 byte_equal False lf_normalized_equal True
etc/init.d/rcS base_bytes 490 repo_bytes 522 byte_equal False lf_normalized_equal True
etc/init.d/S50service base_bytes 2090 repo_bytes 2173 byte_equal False lf_normalized_equal True
```

Сравнение выполнялось Python `a.replace(b'\r\n',b'\n') ==
b.replace(b'\r\n',b'\n')`; старые хеши рабочего дерева выше сохраняются.
Для узлов выполнено `strings -a "$p/usr/lib/libambamem.so.1" | grep -E
'^/dev/' | sort -u`, вывод:

```text
/dev/amba_dspmem
/dev/amba_heapmem
```

Строки бинарника не доказывают открытие узлов, их существование в runtime,
либо связь каждого с конкретным сервисом. В статическом `dev/` обнаружены
только два перечисленных character node, но `S10mdev` запускает динамическое
создание; отсутствие файла в распаковке не доказывает отсутствия в runtime.
