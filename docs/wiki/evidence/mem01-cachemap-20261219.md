# MEM-01: новый обратный срез Linux mapping attributes

## Результат

**PARTIAL.** Новый метод вместо повторного DSP source search:
сопоставление literal flags Linux userspace с точным kernel mmap CFG.
Установлено условное очищение маски `0x3c` mapping attributes перед
remap. Значение каждого memory-type bit и сквозная coherency не
выводятся только из этого маскирования; DSP retention не доказан.

## Источники и инструменты

* Stock Linux `_part_lnx.a9s`, size 5762864, metadata SHA-256
  `d2a56ebe33f42866466b37b4a8ac29cf79a5c60c035ea776c431567ddeec1f7f`,
  ARM LE, analysis mapping `0x40008000..0x40586f2f`,
  file offset VA−`0x40008000`; metadata imageBase 0 отдельно.
* Stock `libambamem.so.1`, size 5084, прежний manifest SHA-256
  `e5196b2aceb9a78436e37dad055bff077299415e55822148b1a8887db5197e39`;
  Ghidra base `0x10000`, ELF VA/file offset отдельно.
  Предыдущее первичное `libambamem-export.txt` — в
  `linux-shared-buffer-mem01-20261219`.
* Durable-каталог нового среза:
  `F:\TEMP\opencode\yi-preserved-20261219\mem01-cachemap-20261219`.
  Сохранены `cachemap_symbols.py`, `cachemap-symbols.txt`,
  `cachemap_open_literal.py`, `open-literal.json`,
  `kernel-cachemap.txt`, `headless.log`.

Python читал target bytes как данные, без их исполнения.
Kallsyms decoder переиспользует установленную схему, но выбирает
новые symbols `amba_heap*`/mapping вместо IPC router.
Выделено 28519 names; `amba_heap_mmap=4027f2cc`,
`remap_pfn_range=400b11f8`.
Изолированный существующий kernel-проект `Ipc01Kernel` открыт
`-readOnly -noanalysis`, общая GUI-база не изменялась.
Headless exit 0; лог показывает выполнение exporter и discard changes,
без SCRIPT ERROR. Экспорт трёх запрошенных функций с raw instructions
и декомпиляцией сохранён; все `DECOMPILE true`.

## Точные новые рёбра

1. Прежний полный экспорт `AmbaMem_mmap`:
   `000108dc` загружает flags literal из `00010a80`,
   `000108e0` — имя `/dev/amba_heapmem`, `000108e4` вызывает `open64`.
   Новое data-only ELF извлечение учитывает PT_LOAD, не предполагает
   равенство всех VA и offsets: Ghidra VA `0x10a80`, ELF VA `0xa80`,
   file offset `0xa80`, raw `02101000`, u32le **`0x101002`**.
   Бит `0x1000` установлен.
2. Kernel `amba_heap_mmap` `4027f2cc..4027f3ab`:
   под локальным lock получает type-0 descriptor через `4002049c`,
   требует совпадение длины VMA с размером descriptor; это отдельный
   запрос, не доказанное равенство предыдущему ioctl.
3. `4027f31c` читает file `+0x1c`, `4027f324` VMA `+0x24`,
   `4027f328 tst #0x1000`. При установленном бите
   `4027f37c bic r4,r4,#0x3c`; возврат в `4027f330`.
   Если бит не установлен — очистки в этой функции нет.
4. `4027f334` сохраняет результат в VMA `+0x24`;
   `4027f33c` передаёт его пятым аргументом на стек,
   `4027f348` вызывает `remap_pfn_range` с PA>>12,
   началом VMA, её длиной и этими attributes.
   Обычные error/normal exits полного mmap body сохранены.

Композиция с client literal требует стандартного успешного open64/
syscall пути, сохраняющего этот flag bit в file flags. Сам syscall/
libc path этим срезом не экспортирован, потому данное условие явно
сохраняется. Численные runtime flags или VMA не наблюдались.
Не отождествлять здесь маску `0x3c` с полностью доказанным hardware
memory type без дальнейшей связи target PTE encoding и MMU/cache mode.
Анализ касается cache correctness, не ослабления доступа или защит.

## Воспроизведение

Из Windows корня проекта:

```powershell
wsl --exec python3 /mnt/f/TEMP/opencode/yi-preserved-20261219/mem01-cachemap-20261219/cachemap_symbols.py
wsl --exec python3 /mnt/f/TEMP/opencode/yi-preserved-20261219/mem01-cachemap-20261219/cachemap_open_literal.py
```

Для нового read-only экспорта в собственный output path:

```powershell
& 'E:\Soft\ghidra_12.2_PUBLIC\support\analyzeHeadless.bat' `
  'Z:\opencode\ipc01-kernel-20261219' Ipc01Kernel `
  -process _part_lnx.a9s -readOnly -noanalysis `
  -scriptPath 'F:\TEMP\opencode\yi-preserved-20261219\ipc01-receiver-20261219' `
  -postScript ExportReceiverEdges.java '<new-output.txt>' 4027f2cc 400b11f8 40017f14
```

## Блокер полного критерия

Новый срез заменяет неизвестный client flag/mmap branch конкретными
байтами и условиями. Остаются точная интерпретация memory attributes
нижней PTE/cache реализацией и связь с RTOS cache operations, а также
прежнее правило DSP payload retention/reuse. Даже доказанная uncached
Linux view сама по себе не доказывает удержание producer или отсутствие
dirty aliases с другой стороны. MEM-01 остаётся PARTIAL.
Никаких firmware execution, эмуляции, устройств, публикации или
независимого промежуточного аудита не было.

## Продолжение: target PTE writer и сравнение RTOS operations

Новые `kernel-pte.txt`, `kernel-cache-setup.txt`,
`headless-pte.log`, `headless-cache-setup.log` получены тем же
read-only exporter в изолированном kernel-проекте, оба exit 0.
Kallsyms decoder `cachemap_pte_symbols.py` установил:

* `40019800 cpu_v7_set_pte_ext`;
* `40016f40 __sync_icache_dcache`;
* `40016d50 flush_cache_range`;
* `40542c64 __v7_ca9mp_setup`, `40542c74 __v7_setup`.

Последние два entry points Ghidra объединяет в одно тело с возвратом
`40542d14`. Это не два независимых setup CFG; использованы raw инструкции.

### Маска проходит до hardware PTE

Полный `cpu_v7_set_pte_ext` body `40019800..40019857` сохранён:

1. `40019800` записывает software PTE.
2. `40019804 bic r3,r1,#0x3f0`,
   `40019808 bic r3,r3,#3` оставляют от исходного PTE, среди прочего,
   C/B bits `0xc`, но очищают поля, конвертируемые дальше.
3. `4001980c` добавляет extension r2,
   `40019810` — constant `0x12`.
   `40019814/18` переносит software bit `0x10` в hardware `0x40`.
4. Остальные additions в этом body — `0x200`, `0x20`, `1`
   либо обнуление descriptor. Они не добавляют cache bits `0x1cc`.
5. `4001984c` пишет hardware descriptor по `pte_pointer+0x800`;
   `40019850 mcr p15,0,r0,c7,c10,1` выполняет clean PTE cache line,
   затем обычный возврат. Это maintenance page table, не payload.

Предыдущее `remap_pfn_range` создаёт software PTE из
`mapping_attributes | (PFN << 12)` и передаёт extension `0` или
`0x800` (`kernel-cachemap.txt:188–204`, следующие page iterations
сохранены в том же полном body). Поэтому при выбранном flag branch
после `attributes &= ~0x3c` hardware cache mask `0x1cc`
равна нулю: TEX[2:0]/C/B не выставляются этим путём.

`cachemap_config_literals.py` сохраняет raw constants и чистое
integer-field calculation для всех 4096 low attribute patterns
с двумя допустимыми extensions: 8192 cases, cache mask всегда 0.
Это вычисление полей по сохранённым инструкциям, не исполнение
или эмуляция target и не независимый аудит прошивки.

### Memory-type setup и граница вывода

В setup `40542cec/f0` загружаются literal values,
`40542cf4/f8` записывают CP15 c10,c2,0/1:
`0xff0a81a8` и `0x40e040e0` (PRRR/NMRR в ARMv7).
`40542d00..d14` формирует возвращаемое control value с masks
`clear=0x2120c302`, `set=0x10c03c7d`. Set содержит TRE bit 28;
не утверждается, что caller и runtime фактически установили это значение.
Raw literals с VA/file offsets сохранены в `cache-config-literals.json`.

При стандартном ARMv7 short-descriptor interpretation TEX/C/B=0
задаёт strongly-ordered/non-cacheable memory type; с показанным
PRRR type-0 bits также нулевые. Этот условный вывод требует выбранного
режима трансляции, успешной установки PTE, сохранности registers и
отсутствия последующей смены mappings. Фактический active MMU/cache
configuration, все aliases и outer-cache state не наблюдались.
Поэтому корректнее фиксировать доказанные поля и условия, а не
объявлять runtime view безусловно uncached.

### RTOS: raw-инструкция важнее имени decompiler intrinsic

Повторно использовано первичное, уже сохранённое
`mem01-shared-payload-20261219/rtos-export.txt`, без повторного экспорта:

* Peek `a0478e64` вызывает `a04987f0(A,N)`, wrapper на
  `a049882c` переходит к `a04a2568`.
* Нулевой N возвращается сразу. Для обычного не-overflow диапазона
  начало выравнивается вниз на 32, конец задаётся `A+N−1`.
* При `*([a062db80]+0x100)==0` ветвь `a04a27e4..a04a2808`
  содержит DSB, цикл `a04a27f0`:
  raw `3ebf07ee`, `mcr p15,0,r11,c7,c14,1`,
  шаг `0x20`, завершающий DSB и return.
  По ARMv7 это **clean+invalidate by MVA**, не только invalidate.
  Прежнее имя decompiler intrinsic `Invalidate_Data_Cache_by_MVA`
  для этой ветви вводит в заблуждение; raw имеет приоритет.
* В другой configuration branch сохранены отдельные clean
  `c7,c10,1`, затем clean+invalidate `c7,c14,1`, conversion и
  outer callbacks/register writes. Их полный coherency contract
  всё ещё условен.
* Отдельный producer/helper `a049878c → a04a2038` в
  `mem01-completion-20261219/rtos-export-v2.txt` содержит
  `c7,c6,1` — **invalidate**, включая ordinary DSB/32-byte loop.
  Эти два helper нельзя называть одной и той же операцией.

Linux non-cacheable fields плюс RTOS cache maintenance уточняют
выбранный обмен, но не доказывают отсутствие dirty aliases на всех
ядрах, visibility hardware DSP writes, правильность outer operations
или запрет producer reuse до Remove. Сохранены условия wrap/валидного
диапазона и identity выбранного FIFO. **MEM-01 PARTIAL**.

Последующее [outer-cache evidence](mem01-outer-cache-20261219.md)
разрешило начальные callbacks как две return-0 leaf-функции и
зафиксировало точные MMIO-команды. Нельзя считать эти callbacks
lock или аппаратным completion без дополнительного evidence.
Продолжение того же документа нашло post-init writer и sync wrappers;
no-op вывод ограничен исходными cells. Также найдена target controller
init с by-way wait; полный первичный TRM и точная revision applicability
пока не установлены.
