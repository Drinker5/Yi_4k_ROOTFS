# Базовая сборка YI 4K в WSL2

## Результат опыта

Первая базовая сборка без намеренных изменений исходников имела **1266 отличий прав**. Во втором эксперименте ниже права восстановлены по распакованному базовому RFS и совпадение проверено повторной распаковкой полного образа. Функциональная неизменность на устройстве не доказана. Оба образа — исследовательские артефакты, не кандидаты к установке или аппаратной пробе.

База и сборочный коммит: тег `v1.10.52` → `6a6e87526f3985ec8bfddb4e7b0074d51f9d3b52`. `cmdYi` закреплён на `142dd869502bf57de6b55f4d7121dfad33c89776`, его вложенный `Yi4kAPI` — `62b999bc7287b0d5b3f306b7fb8a46a3afca991f`. Инструмент `psolyca/Xiaomi_Yi_4k_Camera`, ветка `unpacker`: `e47664877c910b7b4039f4f425ae09397b3a3e4d`.

Ubuntu 22.04 WSL2, сборочный checkout `/home/gleb/yi-build-stage2/rootfs` на ext4 `/dev/sdf`, вне `/mnt/e`. Исходный образ скопирован с `E:\Devices\yi-camera\YI-4K-Z16-v1.10.52-psolyca.bin` и побайтово совпал с [публичным релизом](https://github.com/psolyca/Yi_4k_ROOTFS/releases/download/v1.10.52/firmware_1.10.52.bin). Проверка независимой подписи не проводилась.

| Файл в `/home/gleb/yi-build-stage2/` | SHA-256 |
|---|---|
| `base.bin`, `public.bin` | `d24ce6c53fa2811fe42a11290c23cffbf8f3a1e9b66789a3a04d30db19549c5b` |
| `rootfs/baseline-rebuilt.bin` | `48102cd1b6f5f0d4d2b747c9c621506f4f7f05c53c80cf3d30cec33ae9e126ff` |
| `base-parts/_part_rfs.a9s` | `43f69b3148b143bec882c3de4f2601be9f75a7b652f2e4ef07da4289a3efc1f7` |
| `rootfs/rebuilt-parts/_part_rfs.a9s` | `b8f83c589ef066be87adc72ddf636cd6a3dab7a39adcbf8f3cc48f840ab7475b` |

Извлечённый из собранного полного образа RFS побайтово совпал со сборочным `rootfs/parts/_part_rfs.a9s`. Логи: `build.log`, `base-unpack.log`, `rebuilt-unpack.log`, `base-unsquash.log`, `rebuilt-unsquash.log` в `/home/gleb/yi-build-stage2/`.

## Выполненные команды

Зависимости: Git, Python 3, sudo и squashfs-tools с LZO. Команды подготовки выполнены от обычного пользователя:

```bash
mkdir -p ~/yi-build-stage2
cd ~/yi-build-stage2
git -c core.autocrlf=false -c core.symlinks=true clone https://github.com/psolyca/Yi_4k_ROOTFS.git rootfs
cd rootfs
git config core.autocrlf false
git config core.symlinks true
git checkout --detach v1.10.52
git submodule update --init --recursive
git rev-parse HEAD; git rev-parse 'v1.10.52^{}'; git submodule status
bash -n build.sh
cd ..
git clone --branch unpacker --single-branch https://github.com/psolyca/Xiaomi_Yi_4k_Camera.git
cp /mnt/e/Devices/yi-camera/YI-4K-Z16-v1.10.52-psolyca.bin base.bin
curl -fL -o public.bin https://github.com/psolyca/Yi_4k_ROOTFS/releases/download/v1.10.52/firmware_1.10.52.bin
sha256sum base.bin public.bin
cmp base.bin public.bin
mkdir -p rootfs/parts
python3 Xiaomi_Yi_4k_Camera/firmware_unpacker/amba_fwpak_yi.py -vvv -x -f base.bin -d parts
rmdir rootfs/parts
mv parts rootfs/parts
```

`bash -n` и `cmp` прошли. Распаковщик разрешает `-d` относительно директории файла образа, а не текущего каталога — поэтому извлечённый `parts` перемещён в сборочный checkout. При распаковке напечатано предупреждение `Detection finished with unusual condition ... entry larger than file; expecting 16 entries`; контрольные суммы всех восьми непустых записей и общая контрольная сумма совпали. Предупреждение инструмента само по себе не устранено.

Перед запуском проверены `pwd -P`, `findmnt -T .`, `realpath 1.10.9 parts/_part_rfs.a9s`, `_header.a9h`, отсутствие `1.10.9/dev/{console,null}`. Git-симлинки проверены как реальные ссылки; `file build.sh` показал ASCII Bash без CRLF. Путь rootfs и перезаписываемый RFS находились исключительно внутри выделенного дерева. `sudo -n true` от пользователя потребовал пароль, поэтому сборка выполнена через WSL root, а не с обходом sudo для пользовательского дерева:

```powershell
wsl -d Ubuntu-22.04 -u root -- bash -c 'cd /home/gleb/yi-build-stage2/rootfs && bash build.sh -r 1.10.9 -s parts/_part_rfs.a9s -f baseline-rebuilt.bin > /home/gleb/yi-build-stage2/build.log 2>&1'
```

Скрипт меняет владельца всего `1.10.9`, создаёт символьные устройства, копирует файлы подмодулей и удаляет целевой SquashFS; **никогда не запускать на рабочем дереве или с непроверенными путями**. Запуск от root оставляет дерево принадлежащим root. Скрипт напечатал успешную упаковку, но завершающий `cp .../_part_lrtos.bak` завершился ошибкой: `.bak` не создаётся без `-o/-n`. Нулевой код обёртки не является доказательством успеха: отдельно проверены файлы и повторная распаковка.

## Сравнение поставляемого файла

Выполнено от root в `/home/gleb/yi-build-stage2`:

```bash
python3 Xiaomi_Yi_4k_Camera/firmware_unpacker/amba_fwpak_yi.py -x -f base.bin -d base-parts > base-unpack.log 2>&1
python3 Xiaomi_Yi_4k_Camera/firmware_unpacker/amba_fwpak_yi.py -x -f rootfs/baseline-rebuilt.bin -d rebuilt-parts > rebuilt-unpack.log 2>&1
unsquashfs -processors 2 -d base-tree base-parts/_part_rfs.a9s > base-unsquash.log 2>&1
unsquashfs -processors 2 -d rebuilt-tree rootfs/rebuilt-parts/_part_rfs.a9s > rebuilt-unsquash.log 2>&1
diff -qr base-parts rootfs/rebuilt-parts
sha256sum base.bin rootfs/baseline-rebuilt.bin base-parts/_part_rfs.a9s rootfs/rebuilt-parts/_part_rfs.a9s rootfs/parts/_part_rfs.a9s
```

Оба SquashFS распакованы без ошибки: 1191 обычный файл, 144 каталога, 832 ссылки, два устройства. Рекурсивное сравнение через Python `os.walk(..., followlinks=False)` и `lstat` для 2169 путей, включая корень: состав и типы совпали; SHA-256 каждого обычного файла, цели симлинков, major/minor устройств, uid и gid совпали. Но режимы различаются у 1266 путей: например, `bin/busybox` и `etc/init.d/rcS` 0775 → 0755, `etc/TZ` 0664 → 0644. Вероятное объяснение — Git не хранит общие Unix-права, а checkout/umask нормализует их; влияние на работу не проверено. Время, hardlink-топология, ACL и xattrs отдельно не сравнивались; сборка явно использует `-no-xattrs`.

`diff -qr` показывает совпадение всех разделов `.a9s` кроме RFS, включая `lrtos`, `lnx`, `romfs`, `dsp`, `fdt`, `bst`, `bld`, `fw_up`. Все `.a9h` различаются; в проверенных `_header.a9h` и `_part_lrtos.a9h` обнаружена изменившаяся строка времени генерации. Остальные различия заголовков отдельно не классифицированы. Побайтовое отличие SquashFS ожидаемо, но отличие прав — существенное и не должно маскироваться этим фактом.

Проверки на камере и microSD, загрузка, Files/Wi-Fi Live, аппаратное восстановление и независимый допуск не выполнялись. Для завершения этапа требуется разобраться с режимами, воспроизвести права базы и заново сравнить именно полученный полный образ; текущий результат не устанавливать.

## Второй эксперимент: восстановление режимов базового образа

Первый результат выше сохранён для истории. Во втором отдельном checkout `rootfs-modefix` использованы тот же тег и закреплённые подмодули, изменений upstream `build.sh` и файлов rootfs в репозитории нет. После штатного `build.sh` его SquashFS распакован в **отдельное подготовленное дерево** `modefix-prepared`: это восстанавливает в дереве файлы подмодулей, которые скрипт удаляет из своего рабочего `1.10.9` после сборки. Источник прав — `base-tree`, извлечённый из проверенного публичного базового RFS, а не первый пересобранный образ.

`tools/build/compare_rootfs.py` до любого `chmod` сравнил все относительные пути, типы, содержимое обычных файлов (SHA-256), назначения ссылок, номера устройств, uid/gid и группы жёстких ссылок обычных файлов. Состав и типы совпали, отличались только режимы 1266 путей; hardlink-групп обычных файлов нет в обоих деревьях. Только после этого выполнено копирование режимов для не-симлинков, затем автоматическая повторная проверка. Симлинки не разыменовываются и `chmod` на них не вызывается. Инструмент предназначен для изолированных доверенных деревьев, не для параллельно изменяемых или враждебных деревьев. **Восстановление режимов разрешено только для этой базовой сборки без изменений**: инструмент откажется работать при другом составе, содержимом, типах, владельцах или hardlink-группах.

Основные фактически выполненные команды (пути в WSL; checkout и дерево принадлежат root после build):

```bash
cd /home/gleb/yi-build-stage2
git -c core.autocrlf=false -c core.symlinks=true clone rootfs rootfs-modefix
cd rootfs-modefix
git config core.autocrlf false; git config core.symlinks true
git checkout --detach 6a6e87526f3985ec8bfddb4e7b0074d51f9d3b52
git submodule update --init --recursive
cp -a ../base-parts parts
pwd -P; findmnt -T .; realpath 1.10.9 parts/_part_rfs.a9s
# Убедиться также, что dev/console и dev/null отсутствуют, а пути выше
# указывают в rootfs-modefix, до следующего шага!
bash -n build.sh
```

Далее от root (`wsl -d Ubuntu-22.04 -u root`), из `rootfs-modefix`:

```bash
bash build.sh -r 1.10.9 -s parts/_part_rfs.a9s -f preliminary.bin > ../build-modefix.log 2>&1
cd ..
unsquashfs -processors 2 -d modefix-prepared rootfs-modefix/parts/_part_rfs.a9s > modefix-prepared-unpack.log 2>&1
cp /mnt/e/Coding/Yi_4k_ROOTFS/tools/build/compare_rootfs.py compare_rootfs.py
python3 compare_rootfs.py base-tree modefix-prepared > modefix-before.log || true
python3 compare_rootfs.py base-tree modefix-prepared --restore-base-modes > modefix-restore.log
cd rootfs-modefix
realpath parts/_part_rfs.a9s ../modefix-prepared # проверить оба пути!
rm parts/_part_rfs.a9s
mksquashfs ../modefix-prepared parts/_part_rfs.a9s -comp lzo -no-xattrs -processors 2 > ../modefix-squash.log
python3 ../Xiaomi_Yi_4k_Camera/firmware_unpacker/amba_fwpak_yi.py -vvv -p -f /home/gleb/yi-build-stage2/rootfs-modefix/baseline-modefix.bin -d parts > ../modefix-pack.log 2>&1
python3 ../Xiaomi_Yi_4k_Camera/firmware_unpacker/amba_fwpak_yi.py -vvv -x -f baseline-modefix.bin -d modefix-final-parts > ../modefix-unpack.log 2>&1
cd ..
unsquashfs -processors 2 -d modefix-final-tree rootfs-modefix/modefix-final-parts/_part_rfs.a9s > modefix-final-unsquash.log 2>&1
python3 compare_rootfs.py base-tree modefix-final-tree > modefix-final-compare.log
diff -qr base-parts rootfs-modefix/modefix-final-parts
```

Второй `build.sh` также сообщил об отсутствующем `_part_lrtos.bak`, но предварительный SquashFS был проверен непосредственно. Сборка окончательного SquashFS и упаковка выполнены отдельно; выходной файл удалён только после проверки реального пути. Python-инструмент, использованный в опыте, имел SHA-256 `f6bd5d45ec256037381947c5a8bd59582a6b705216045fad6c1f5b39547bee17`.

**Итог повторной распаковки именно полного образа:** 2169 путей с корнем, ни одного отличия состава, типов, режимов, UID/GID, SHA-256 содержимого, целей симлинков или major/minor. Оба дерева: 1191 файл, 144 каталога, 832 симлинка, 2 устройства. Дополнительная сверка `lstat` для всех типов: ни одной группы путей с общим inode в обоих деревьях. `unsquashfs -s` для обоих разделов: SquashFS 4.0, LZO, блок 131072, 2169 inode, `Xattrs are not stored`; `os.listxattr(..., follow_symlinks=False)` вернул пустой список для каждого пути. **Отличие:** `mtime` всех 2169 путей изменилось; даты checkout не восстанавливались.

Все не-RFS `.a9s`, включая `lrtos` и извлечённый `fdt`, совпадают побайтово. Все девять текстовых `.a9h` сравнены целиком: различается **только комментарий `# Generated on ...`**, созданный при распаковке, значения полей совпадают. Это классификация текстовых файлов распаковщика, не утверждение о побайтовом совпадении бинарных заголовков: контрольные суммы RFS и общего образа закономерно пересчитаны.

**Почему распаковщик пишет `entry larger than file`:** после 16 записей `amba_extract` пытается прочитать первые 8 байт следующей структуры как ещё одну запись. На смещении `0xa4` в обоих образах лежит `1c ca 00 10 01 00 00 00`: получилась бы длина `0x1000ca1c`, больше файла. Инструмент возвращается на 8 байт и читает 192 байта `post_head_data`. Проверено, что **весь** этот блок совпадает с константой распаковщика в обоих файлах; длины 16 записей приводят точно к 20‑байтному хвосту. Его первые 16 байт совпали с `post_file_data`, последние четыре — с независимо вычисленным `zlib.crc32(data[:-20])`, little-endian: `131c785c` у релиза, `ba8d03d9` у второго образа. Для этих файлов предупреждение относится к эвристике конца таблицы; проверка длин и контрольных сумм прошла.

| Артефакт в `/home/gleb/yi-build-stage2` | SHA-256 |
|---|---|
| `base.bin` | `d24ce6c53fa2811fe42a11290c23cffbf8f3a1e9b66789a3a04d30db19549c5b` |
| `rootfs-modefix/baseline-modefix.bin` | `c4da8328d37fdefd17fe39e65b1848669fe368a80939572daf9d36d3edd6bb3c` |
| `rootfs-modefix/parts/_part_rfs.a9s` и извлечённый `rootfs-modefix/modefix-final-parts/_part_rfs.a9s` | `bffe0d4ce0fc1dce5aef6422a39bf341a5ddebfd98d8260da76593ac1b1bd3ac` |

Логи второго опыта — `modefix-before.log`, `modefix-restore.log`, `modefix-squash.log`, `modefix-pack.log`, `modefix-unpack.log`, `modefix-final-unsquash.log`, `modefix-final-compare.log` в `/home/gleb/yi-build-stage2`. Несовпадение прав первой сборки устранено для второго артефакта; аппаратные и функциональные испытания, независимое ревью и безопасность установки не проверялись.

Финальная версия `tools/build/compare_rootfs.py` (SHA‑256 `95428ae6b55d846945f3f4f83b64db818e7209570ec3e4175e6b3e81f067007f` при LF) дополнительно отклоняет отсутствующий или символьный корень и ошибки обхода каталога. Ею повторно сравнены `base-tree` и `modefix-final-tree`: 2169 путей, расхождений нет. На паре временных деревьев проверены восстановление режима файла с жёсткой ссылкой и отказ до изменения режима при расхождении содержимого.
