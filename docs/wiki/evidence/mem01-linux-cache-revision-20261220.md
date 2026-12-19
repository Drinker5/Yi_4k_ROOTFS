# MEM-01: существующие Linux-экспорты и L2 Cache ID

**Итог: имеющихся проверенных экспортов недостаточно** для определения
Linux L2 Cache ID/revision и выбора sync offset. В конечном корпусе ниже
не обнаружено уже обозначенного тела L2 init/sync/callback target. Это не
доказательство отсутствия такого кода или символов во всём ядре.

## Идентичность и конечный scope

Выбран stock `_part_lnx.a9s`, размер 5762864, ARM LE, mapping
`40008000..40586f2f`, file offset = VA − `40008000`, metadata imageBase 0.
SHA-256 `d2a56ebe33f42866466b37b4a8ac29cf79a5c60c035ea776c431567ddeec1f7f`
**переиспользован** из metadata первичных `kernel-cachemap.txt:1`,
`kernel-pte.txt:1`, `kernel-cache-setup.txt:1`; повторного полного hash нет.
Это не marked RTOS и не upstream source.

Проверены пять файлов, прямо перечисленных в
[cachemap evidence](mem01-cachemap-20261219.md#источники-и-инструменты):
`cachemap-symbols.txt` (27 строк), `cachemap-pte-symbols.txt` (9),
`kernel-cachemap.txt` (653), `kernel-pte.txt` (207),
`kernel-cache-setup.txt` (188) в
`F:\TEMP\opencode\yi-preserved-20261219\mem01-cachemap-20261219\`.
В каждом literal case-insensitive поиск каждого из семи имён
`l2x0_init`, `l2x0_of_init`, `cache_sync`, `l2x0_cache_id`,
`outer_cache`, `CACHE_ID`, `L2C-310` дал **0 строк**.
Это именно проверка текста пяти файлов: списки символов заранее
отфильтрованы, а не полная инвентаризация всех 28519 names
(`cachemap_symbols.py:18–37`); имена могут отсутствовать в экспорте.
Иные архивные каталоги не обходились.

## Конечная таблица имеющихся тел

| Тело / первичный export | Cache ID / guards и точные границы |
|---|---|
| `4027f2cc`, `400b11f8`, `40017f14`; `kernel-cachemap.txt:3–4,104–106,629–630` | Запрошенные тела mmap, remap и memory-type lookup. Обозначенного L2 init/sync/callback тела среди этих requests нет; они не устанавливают происхождение L2 MMIO base. |
| `40019800`, `40016f40`, `40016d50`; `kernel-pte.txt:3–13,77–81,185–186` | PTE writer и CPU cache-related bodies, а не идентифицированные L2 init/sync targets. Например `40019800` `001080e5`, file offset `0x11800`, пишет PTE через входной pointer (`kernel-pte.txt:54`); это не Cache ID read. |
| `40542c64/40542c74`, одно объединённое тело; `kernel-cache-setup.txt:3–4,51–76,96–98` | `40542c84` `100f10ee`, offset `0x53ac84`, — `mrc p15,...cr0,cr0,0`: CPU Main ID, **не** MMIO `C+0`. `40542c88` `ffa400e2`, offset `0x53ac88`, маскирует CPU ID `0xff000000`; на `40542c8c` сравнение с `0x41000000`. Последующие CPU-ID проверки и `40542cc0` `30af11ee`, offset `0x53acc0`, читают CP15 Auxiliary Control, не `C+104` внешнего L2. Эти guards не показаны как выбор L2 sync. |
| L2 init `l2x0_init`/`l2x0_of_init`, L2 sync `cache_sync`, Cache ID/outer callbacks | Соответствующее идентифицированное тело/edge **не доступно в перечисленных exports**. Отсутствуют установленный Linux MMIO-base provenance, read/store Cache ID, mask/compare revision, callback assignment и guard записи `+730/+740` либо polling. Нельзя приписать target конкретный CONFIG или upstream pattern. |

Primary строки — адреса и байты выше; полный конечный список requests и
поисковые counts сохранены в
`F:\TEMP\opencode\yi-preserved-20261219\mem01-linux-cache-revision-20261220\checks.log`.
Там же `finite_check.py`, `manifest.txt`, `exit.txt`: **4/4** точечных
сравнений с данными исходного Linux-образа, exit 0. Автоматически
сравнивались только bytes; интерпретация CP15 и отсутствие обозначенных
L2 тел — ручной вывод по указанным материалам, не новый CFG/export и не
проверка всех возможных безымянных тел.

## Применимость и остаток

Динамическое значение silicon ID и integration не наблюдались; совпадение
Linux и RTOS MMIO bases не установлено. Нет target config evidence для
`CONFIG_PL310_ERRATA_753970`; наличие опции upstream не означает её выбора.
Численное соответствие revision r3p0 по этим primary target-материалам
не установлено, поэтому оно не угадывается.

[Уже сохранённый Kconfig help](mem01-pl310-753970-help-20261220.md#полный-блок-help)
относится к PL310 r3p0: при некоторых условиях эффект на store buffer
сохраняется **после completion** и препятствует слиянию дальнейших writes;
описанная замена — `0x730` на `0x740`. Отсутствие показанного workaround
или polling не доказывает отсутствия completion, coherency defect или timeout.
Предыдущая [RTOS-проверка 28/28](mem01-target-cache-revision-20261220.md)
относится только к выбранным RTOS функциям и не переносится на Linux.

Полный ownership/retention/reuse/coherency contract не закрыт;
[матрица](firmware-plan-final-audit-20261220.md#матрица): MEM-01 PARTIAL,
16 DONE / 20, 3 PARTIAL, 1 OPEN. Устройство, целевой код и сеть не
использовались; иных новых экспортов не создавалось.
