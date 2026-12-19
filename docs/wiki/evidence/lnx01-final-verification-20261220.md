# LNX-01: итоговая автоматическая сверка, 2026-12-20

**PASS по составу и полям опубликованных inventory** для указанного локального
rootfs, с ограничениями ниже. Это не проверка runtime, ABI или всей файловой
системы. Статус плана этим документом не изменяется.

Источник: `/home/gleb/yi-build-stage2/base-tree` в WSL Ubuntu-22.04,
не alternative tree и не readback устройства. Входы:
[ELF CSV](linux-userspace-manifest-20261219.csv),
[aliases CSV](linux-elf-aliases-20261219.csv),
[модульный manifest](linux-modules-20261219.md#команда-и-результат) —
36 машиночитаемых строк с разделителем `|` в текстовом блоке, не отдельный CSV,
и [manifest исходных образов](firmware-payload-manifest-20261219.csv).
Модульные строки скрипт разбирает непосредственно из опубликованного блока,
не создавая подогнанный исходный manifest.

## Результат

* Полный обход обычных файлов на той же filesystem, без следования symlink:
  ELF manifest/rootfs 245/245, modules manifest/rootfs 36/36. Модули входят
  в ELF, а не добавляются к ним. Missing, extra, duplicate и отличий полей 0.
* Для каждого ELF сверены `path`, `size`, `sha256`, `class`, `machine`,
  `type`, `interpreter`, упорядоченный `needed` из host `readelf`.
  Для каждого `.ko` дополнительно сверены `path`, `size`, `sha256`,
  `vermagic`, `depends`, `description` из host `modinfo`; пустой результат
  обозначен исходным `<absent-or-empty>`, завершающий пробел vermagic сохранён.
  Все ошибки команд фиксируются как BLOCKER.
* Разрешены все 832 ссылки в выбранном rootfs оригинальной `resolve` из
  [INV-01 script](firmware-payload-evidence-20261219.py). Получены 460
  `elf-alias`, 368 `non-elf`, 4 `broken`, 0 `outside` и 0 `cycle-or-depth`.
  Все 464 записи CSV проверены по `path`, `link_target`, `class`,
  `resolved_path`, включая отсутствие лишних и недостающих записей;
  отличий 0. `non-elf` намеренно не входят в aliases CSV.
* Исходный stock и RFS прочитаны по точным путям manifest: их размеры и
  SHA-256 соответствуют строкам `stock`/`stock_rfs`, а RFS побайтно равен
  stock slice с `0x1d403e8` длиной 28516352. SHA-256 stock
  `d24ce6c53fa2811fe42a11290c23cffbf8f3a1e9b66789a3a04d30db19549c5b`,
  RFS `43f69b3148b143bec882c3de4f2601be9f75a7b652f2e4ef07da4289a3efc1f7`.
  Связь текущего дерева с извлечением основана также на сохранённом
  `F:\TEMP\opencode\yi-preserved-20261219\inv01-rootfs-proof-20261219-r4.log`:
  `unsquashfs` exit 0, сравнение ELF size/hash и всех targets/resolution
  ссылок с base-tree без отличий. Его ELF CSV hash
  `1c0c420e9c940b159d00c8b7cc78cf342aeaab136393629ae9cca99ffe58f73d`
  совпадает с текущим. Новое извлечение в этом проходе не выполнялось.

## Воспроизведение и ограничения

Полный скрипт `verify.py`, команды `commands.txt`, `run.log`, `exit-code.txt`,
машиночитаемые `diff.json` и `result.json`, а также полные наблюдённые ELF,
modules и links JSON сохранены в
`F:\TEMP\opencode\yi-preserved-20261219\lnx01-final-verification-20261220\`.
Exit code **0**, `diff.json` — пустой массив, ошибок 0. Скрипт выполняет
host-инструменты, не target ELF и не загрузку модулей.

Исключения: четыре broken — `dev/log`, `etc/mtab`, `etc/ppp`,
`etc/resolv.conf`; причина и runtime-состояние не установлены. Историческое
извлечение исключало `dev/null` и `dev/console`. Не проверены не-ELF
обычные файлы, права, владельцы, время, hardlinks, аппаратное состояние и
совместимость ABI. Сравнение не утверждает побайтной идентичности всего дерева.
Промежуточный не-каталог или ошибка `lstat` у resolver классифицируется
как broken, а не как установленная причина отсутствия.
