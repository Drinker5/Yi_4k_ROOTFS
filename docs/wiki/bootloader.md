# BLD и остальные разделы: карта и ограниченный boot-path

## Read-only triage четырёх payload

Источник: `ses_d71f9cb07ffeOyV618B1iIQAqc`, локальный каталог
`F:\TEMP\opencode\yi-preserved-20261219\marked-container-build-20261219\parts`.
Это сохранённая стадия экспериментального контейнера, не readback камеры.

| Payload | Байт | SHA-256 |
|---|---:|---|
| BST | 4096 | `dcb31946b6c7e7ef11be09913e088ace60937bdc93bd5264dd8dd259cda051ab` |
| BLD | 55676 | `259ed36093252298186c7e39c5f3400ba307f44224aba467ab885da8e1e5cbd7` |
| FW_UP | 362272 | `3303a78850d1e2de29b1d95817f64f9145dd4a7788539a4cd1e2673692006c7f` |
| ROMFS | 12943360 | `1d29bda9567c7f931e8b5d23bdc43f96479f4d5d46a84e4c4156a3b387c576f1` |

`file` вернул `data` для всех четырёх; ELF header не установлен.
BST/BLD/FW_UP начинаются словами, совместимыми с ARM LE, но это
не карта всех участков. `.a9h mem_addr`: BST 0, BLD `0x10000000`,
FW_UP `0x00100000`, ROMFS 0. Metadata не является доказательством runtime base.

- BST ранее изучался при `0xffff0000`; строка `AmbarellaCamera`
  находится в raw offset `0x610`. Это отдельный адресный контекст.
- BLD: рабочая карта согласуется с metadata и
  [предыдущим исследованием](../usb-boot-origin.md).
- FW_UP: прежний анализ использует `0xa0100000`; соответствие
  metadata `0x00100000` здесь не выведено.
- ROMFS — данные ресурсов, не ARM-код; `strings.bin` связывался
  с offset `0x8aa800` в
  [062](../experiments/062-ранняя-развилка-usb-msc-uvc-часть-04.md).
  Формат всего ROMFS этим не разобран.

Triage: `wc -c`, `sha256sum`, `od -An -tx1 -N16`, `file`,
чтение соседних `.a9h`. Проверены четыре из девяти разделов.
Криптографические механизмы не исследовались.

## Изолированный импорт BLD в Ghidra

В той же дочерней сессии создан отдельный проект:
`Z:\opencode\yi-bld-analysis-20261219-163408\BLD`.
Import и второй headless-проход: exit 0.
Ghidra export: Raw Binary, ARM:LE:32:v7, compiler default,
`ram 10000000–1000d97b`, 55676 байт, хеш BLD из таблицы.
Metadata image base при этом `00000000`; offset равен address−`10000000`.

Начало не было автоматически оформлено функцией. Второй script
дизассемблировал entry (`disassemble_entry=true`) только в отдельном
проекте. Shared RTOS-проект не изменялся, ARM не исполнялся.

## Ограниченный путь обычного SYS boot

1. `10000000–100000c4`: системные регистры и стеки;
   `mrc` на `10000024`, `r1&=3`. Для core 0 после обнуления памяти
   `10000150 → 10006a48`.
2. Init `10006a48–10006b50`: при `10002120()==0`
   вызываются `10002f18`, `10006708`, `10005a64`, затем
   `10006b50 → 10006834`. Назначение всех init не установлено.
3. Selector читает byte состояния, вызывает `100027b8`.
   При подходящих предыдущих ветвях, исходном byte≤2 и нулевом
   результате выбирается `100069d4`, `r7=1,r6=1`.
   Строка `1000c484`: `Normal sys boot, Will enter sys`.
   Названия user PTB[1]/SYS_SW основаны также на прежнем исследовании.
4. `10006920 → 10002308(1,1)` получает запись:
   base из `[1000cdd8]`, offset `8+0x40`.
   Нулевой размер в `entry+0x34` завершает путь журналом.
   `entry+0x30` преобразуется `1000478c`; результат кладётся
   в `[10441fe4]`.
5. `10006960 → 10002358(1,1,[10441fe4])`.
   Отрицательный результат ведёт к `Read partition failed, return`.
   Для неотрицательного:

```text
10006970 a520a0e3 mov r2,0xa5
10006980 002083e5 str r2,[r3]    ; r3=1000d048
10006994 003094e5 ldr r3,[r4]    ; r4=10441fe4
10006998 03f0a0e1 mov pc,r3
```

Между записью и переходом есть вызов `10003c74` и журналирование.
Raw-байты выборочно сверены агентом с экспортом.
Вторичный core ждёт `[1000d048]==0xa5` в `100000d4–100000e0`,
затем `100000f0 bx r0` по загруженному `[10441fe4]`.

**Доказана передача вычисленного entry**, не конкретное runtime-значение.
Прежняя документация указывает `a0100000` для SYS; новый ограниченный
экспорт независимо не выводит эту константу из runtime PTB.
Проверка/принятие образа оставлены непрозрачным функциональным вызовом,
их обход или ослабление не исследовались.

## Сохранённые первичные артефакты

Долговременный каталог:
`F:\TEMP\opencode\yi-preserved-20261219\bld-ghidra-20261219-163408`.
По отчёту агента сохранены `console.log`, `ghidra.log`,
`extra-console.log`, `extra-ghidra.log`, `paths.txt`, два script и exports:

| Файл | SHA-256 |
|---|---|
| `BldBoundedExport.java` | `3f97e483c97af8f1390cef32843c5a33a15c55af3b2bcaeaa73fc0ca00e9ea34` |
| `BldBootExtra.java` | `fb75a38b98c3dc201fc6a7ead0c25b6a5594fec5b23003d0ee69d4040955501a` |
| `export.txt` | `964587f159e7cc1872e6168e6ef76a77a9961a151cb75bb6f10728a7b434d1b4` |
| `extra.txt` | `5cda2d31d856f52031a38baec957b65c6e230f2e4827a1bcbb3cb4034cbb8a6e` |
| `raw-check.txt` | `ba386fa0f08c373046de867363accbc5827278ee40cec7ecffcd9b9eee9c70e7` |

Координатор сохранил переданный отчёт; все эти хеши здесь не
пересчитывались независимо.

Последующая независимая проверка координатором прочитала каждый из пяти
файлов через Python `Path.read_bytes()` / `hashlib.sha256` и сравнила
с таблицей: **BLD_ARTIFACT_HASHES_PASS 5**. В `console.log` и
`extra-console.log` не найдены строки `Script error` или
`error: cannot find symbol`. Это проверка сохранённых артефактов и
указанных ошибок, не повтор декомпиляции или исчерпывающий анализ логов.

```text
analyzeHeadless.bat <project-dir> BLD -import <_part_bld.a9s>
 -loader BinaryLoader -loader-baseAddr 0x10000000 -loader-fileOffset 0
 -processor ARM:LE:32:v7 -cspec default
 -scriptPath <output-dir> -postScript BldBoundedExport.java <output-dir>\export.txt
 -analysisTimeoutPerFile 180 -max-cpu 2
```

Второй проход: `-process _part_bld.a9s -noanalysis`,
`BldBootExtra.java`. Реальные пути и результаты — `paths.txt`.
Это bounded boot map, не полный разбор BLD, BST, updater или ROMFS.

## Условия и операнды: BLD-01 остаётся PARTIAL

[Накопленный ledger](evidence/bld-conditions-ledger-20261219.md):
309 INS и 7 DATA без raw mismatch, 75 строк branch/call; дополнительный
локальный проход описал 30 предицированных non-branch инструкций, но
179 из 196 позиций call operands остались unknown на границах скрипта.
Это ограничение метода, не невозможность дальнейшего статического разбора.
Непрозрачная граница проверки сохраняется; runtime RAM и handoff неизвестны.
Критерий BLD-01 не закрыт, процент плана не повышается.
Последующий [def-use одного вызова](evidence/bld-conditions-ledger-20261219.md#уточнение-def-use-вызова-0x10006860)
снял локальный `movt`-барьер для `r0`. [Разбор следующего вызова](evidence/bld-call-1000686c-20261219.md)
исключил чтение этого входного `r0` в его выбранном теле. Остальные
операнды и runtime по-прежнему не закрыты.
[Условие ветви `0x100068b0`](evidence/bld-branch-100068b0-20261219.md)
уточнено для двух раздельных чтений; их равенство и runtime неизвестны.
[Следующая ветвь `0x100068c8`](evidence/bld-branch-100068c8-20261219.md)
зависит от третьего чтения; его стабильность относительно предыдущих
не установлена.
