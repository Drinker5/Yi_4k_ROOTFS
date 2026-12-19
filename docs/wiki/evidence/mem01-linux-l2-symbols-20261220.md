# MEM-01: полный kallsyms выбранного Linux — поиск L2 имён

**Тест завершён: имена L2 обнаружены.** Это имена/адреса в таблице
символов, не анализ реализации и не доказательство runtime Cache ID,
revision или выбранного sync offset. MEM-01 остаётся PARTIAL.

## Input и проверяемые границы

Stock `_part_lnx.a9s`, `/home/gleb/yi-build-stage2/base-parts/_part_lnx.a9s`,
5762864 bytes, ARM LE, mapping `40008000..40586f2f`. SHA-256
`d2a56ebe33f42866466b37b4a8ac29cf79a5c60c035ea776c431567ddeec1f7f`
переиспользован из metadata
`mem01-cachemap-20261219/kernel-cachemap.txt:1`, не пересчитан.
В непосредственно указанном каталоге `mem01-cachemap-20261219` сохранённой
полной карты нет; `cachemap_symbols.py:18–38` декодирует таблицу по 28519
записям, но пишет только отфильтрованные имена.

Один запуск копии этого extractor без фильтра и с новым output сохранил
**28519/28519 записей**: первая `400081c0 T asm_do_IRQ`, последняя
`40543658 T _einittext`. Это границы последовательности извлечённой
таблицы, не доказательство наличия всех имён кода или `KALLSYMS_ALL`.
Использовался host parser данных, код target не исполнялся.

Все выходы: `F:\TEMP\opencode\yi-preserved-20261219\mem01-linux-l2-symbols-20261220\`:
`kallsyms-full.txt`, `filtered-statistics.txt` (полный набор результатов,
типы, адреса, дубликаты/aliases), `extract_full.py`, `filter_stats.py`,
`manifest.txt` с командами, `extract.log`, `filter.log`, `exit.txt`.
Оба процесса exit 0. Literal substring matching **case-sensitive** по
имени без type prefix; совпадения разных категорий могут пересекаться.

## Категории и найденные кандидаты

| Строка фильтра | Количество | Результат |
|---|---:|---|
| `l2x0` | 17 | 16 текстовых labels, включая два OF setup/init, и `l2x0_data`; все перечислены ниже. |
| `l2c` | 146 | Все перечислены в `filtered-statistics.txt`; буквальное совпадение включает `l2cap` и не доказывает L2 cache semantics. Соседняя подсистема не исследовалась. |
| `pl310` | 5 | `40019980 t pl310_set_debug`, `4001a614 t pl310_resume`, `4040386c r pl310_data`, `4052c534 t pl310_of_setup`, `4052c714 t pl310_save`. |
| `outer_cache` | 2 | `404f2078 r __ksymtab_outer_cache`, `404f761e r __kstrtab_outer_cache`; это labels метаданных, не доказанное тело callback. |
| `outer_inv` / `outer_clean` / `outer_flush` | 0 / 0 / 0 | Нет данных буквальных подстрок в этой таблице. |
| `ambcache` | 24 | 8 функций и 16 labels ksymtab/kstrtab; полный набор в `filtered-statistics.txt`. |
| `cache_sync` | 4 | `40019ae4 t l2x0_cache_sync` и три labels `page_cache_sync_readahead`, приведённые в полном фильтре; первое входит также в `l2x0`. |

Полный набор `l2x0`:

```text
40019994 t __l2x0_flush_all
40019a1c t l2x0_unlock
40019ae4 t l2x0_cache_sync
40019b3c t l2x0_flush_all
40019b80 t l2x0_clean_all
40019c04 t l2x0_inv_range
40019e48 t l2x0_clean_range
4001a010 t l2x0_flush_range
4001a258 t l2x0_disable
4001a29c t l2x0_is_enabled
4001a408 t l2x0_enable
4001a548 t l2x0_inv_all
4001a5d0 t l2x0_resume
4001a678 T l2x0_init
40403834 r l2x0_data
4052c44c t l2x0_of_setup
4052c76c T l2x0_of_init
```

Для выбранных записей точных повторов `(address,type,name)` нет; среди
всех 28519 записей нет других labels на адресах выбранных записей.
Сумма категорий больше 197 уникальных выбранных записей из-за пересечения
фильтров. Отсутствие имён `outer_*` не исключает inlining, rename,
отсутствие конкретных символов в kallsyms или иной код.

## Точный missing primary edge

Предыдущие пять filtered exports не содержали обозначенных L2 тел.
Теперь конкретные **кандидаты без экспортированного тела в том scope**:
`l2x0_init` `4001a678`, `l2x0_of_init` `4052c76c`,
`l2x0_cache_sync` `40019ae4`; при необходимости связи через OF также
`l2x0_of_setup` `4052c44c`. Этот тест не читает их инструкции, поэтому
не устанавливает MMIO base, `C+0` read, маски revision, callback assignment
или выбор `+730/+740`. Название `pl310` само по себе не доказывает revision
конкретного silicon и не является runtime observation.

Предыдущий [Linux scope](mem01-linux-cache-revision-20261220.md) и
[RTOS scope](mem01-target-cache-revision-20261220.md) не переоткрывались.
Полный ownership/retention/reuse/coherency остаётся неустановленным;
[матрица](firmware-plan-final-audit-20261220.md#матрица): 16 DONE / 20,
3 PARTIAL, 1 OPEN. Без сети, устройства, Ghidra export и эмуляции.
