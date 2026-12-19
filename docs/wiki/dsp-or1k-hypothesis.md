# DSP: проверка подмножества OpenRISC/ORBIS32

## Условие, не принятое заранее

Это **проверка гипотезы по байтам**, не отождествление названий
Ambarella ORC и OpenRISC. Исследуется оригинальный DSP-контейнер
`9b56d1d2cf3bfddc3da06d4d0b7e26543f23708369e1bd13c1afac30c8edea73`.
Payload offsets/размеры — [сверенный каталог](evidence/dsp-resources-20261219.csv).

Источники ISA-кандидата:
[generic module](https://github.com/smaeul/ghidra-or1k/tree/e8c7b4630bc2e5b7a8195128299f47dae24bf745)
и [официальная OpenRISC architecture page](https://openrisc.io/architecture.html).
Проверяемая SLEIGH-версия — ORBIS32, commit
`e8c7b4630bc2e5b7a8195128299f47dae24bf745`.
Модуль лицензирован Apache-2.0, но **не является подтверждённым
Ambarella processor**. Upstream language BE-only.

## Тест jump/nop пар

Источник независимого read-only разбора:
`ses_d71f9cb07ffeOyV618B1iIQAqc`. Координатор повторно прочитал
original raw, пересчитал hash и проверил каждую выбранную пару.
Декодирование word выполнялось отдельно как LE и BE:
opcode `word>>26==0`; target `offset+(sign_extend(imm26)<<2)`;
следующее слово `0x15000000`; target внутри того же payload.

| Payload | Проверенные offsets | LE matches | BE matches | Цели первых четырёх LE |
|---|---|---:|---:|---|
| orccode | `0..0x38`, шаг 8 | 8/8 | 0/8 | `98,20c,298,324` hex |
| orcme | `0..0x18`, шаг 8 | 4/4 | 0/4 | `2c,bc,14c,1dc` hex |
| orcmdxf | `0..0x18`, шаг 8 | 4/4 | 0/4 | `2c,bc,14c,1dc` hex |

Все слова, raw8 и relative targets сохранены в
[CSV теста](evidence/or1k-vector-hypothesis-20261219.csv).
Координатор проверил:

```text
OR1K_VECTOR_HYPOTHESIS_ROWS 16 LE_MATCH 16 BE_MATCH 0
OR1K_FIRST_BLOCK_WORDS_PASS 10 BACKEDGE_TARGET 0xac
HYPOTHESIS_CSV_SHA256 6bbfef6aa8c67a1c5ce46c932ab2b698af2f7b2e117000e23d7dd21b137cdcb8
```

Это не процент распознавания всего бинарника. Адреса — payload-relative
offsets, не установленная DSP base.

## Согласованный первый блок orccode

Цель первой пары `+0x98`:

```text
+098 1ae00000 l.movhi r23,0
+09c aaf78000 l.ori   r23,r23,0x8000
+0a0 1a60dead l.movhi r19,0xdead
+0a4 aa73beef l.ori   r19,r19,0xbeef
+0a8 9ea00000 l.addi  r21,r0,0
+0ac d4159800 l.sw    0(r21),r19
+0b0 9eb50004 l.addi  r21,r21,4
+0b4 e435b800 l.sfne  r21,r23
+0b8 13fffffd l.bf    +0xac
+0bc 15000000 l.nop
```

Это согласуемый control-flow и загрузка констант по проверяемому
подмножеству definitions. Координатор независимо сверил 10 raw-слов
и арифметику обратного перехода. Начальные memory/register значения
и конкретная реализация CPU не известны; выполнение не проводилось.

Другие проверенные targets orcme/orcmdxf начинаются словами,
совместимыми с последовательным обнулением регистров через addi.
В orccode `+0x20c` слово `0x84200004` соответствует lwz в этой модели.

## Контрпримеры и непрозрачные операции

- Orccode `+0xc4=fc600006`, `+0x20c=f0701009` имеют классы
  `cust8`/`cust5` в generic SLEIGH. Их vendor-семантика неизвестна.
- Orcme `+0xac=700203e7` — `cust1`, orcmdxf там `7c0203e7` — `cust4`.
- Orcme/orcmdxf на `+0x20` уже не продолжают проверенную vector-схему:
  трактовка `00040ed1` как jump даёт target вне этих payload.
- Линейная трактовка orccode `+0x1fc/+0x200` даёт jal в предполагаемом
  delay slot другого jal. Это не подтверждённый корректный execution-path:
  могут отличаться границы кода или правила реализации.
- Pinned SLEIGH моделирует один delay slot для jumps/branches; в OpenRISC
  specification эта особенность с определённых revisions опциональна.
  Её наличие во всём Ambarella-коде этим тестом не установлено.

## Решение по гипотезе

**PASS — выбранное LE32-подмножество и первые control-flow блоки**.
Это достаточное основание проверять generic decoder в отдельной среде,
а не отказываться от анализа только из-за отсутствия имени Ambarella.
Это **не** доказательство полной ISA, ABI, custom-операций, memory map
или корректности произвольной декомпиляции.

Изолированная сборка из SLEIGH source и endian-variant завершена:
результат инструмента приведён ниже. Штатная Ghidra и shared RTOS
не изменяются; исходный ucode не патчится.
Инструкции DSP/ARM не исполнялись, камера и криптографические механизмы
не исследовались.

## Реальный импорт и listing в Ghidra 12.2

`yi-build` собрал исходники pinned module, не используя upstream `.sla`
или генератор `sprs.py`. В отдельной копии Ghidra создан language
`OpenRISC:LE:32:hypothesis`: изменён endian и удалены стандартные
exception symbols, поскольку их адреса для DSP не доказаны.
Generic `cspec`, предположение `r0=0` и vendor ABI не валидированы.
SLEIGH завершился с кодом 0, предупредив об одном NOP constructor
и двух преобразованных extensions/truncations.

Один импорт `orccode.bin` выполнен через BinaryLoader без автоанализа.
Base 0 означает исключительно координаты файла, **не DSP runtime base**.
Payload SHA-256 совпал с каталогом:
`9b005a4fabfad2ddfeac71eca88d7968f7d2ddcc3f385d970cdbb7be12f2f1f6`.

После pseudo-disassembly отдельный `DisassembleCommand` создал listing
для 24 ограниченных позиций: `0..0x2c` и `0x98..0xc4`, шаг 4.
Все вызовы вернули `applied=true`; оба headless-прохода сохранили проект.
Listing показывает jump на `+0x98`, последовательность первого блока
и непрозрачный `l.cust8` на `+0xc4`. Это проверка дизассемблера,
не assembler round-trip, не DSP execution и не проверка C-декомпиляции.

Артефакты сохранены:
`F:\TEMP\opencode\yi-preserved-20261219\or1k-feasibility-20261219\`.
Включены исходники, generated module, `BoundedDecode.java`,
`BoundedListing.java`, compiler/headless/listing logs и `SHA256SUMS.txt`.
Координатор перечитал скрипты и listing и проверил все 25 artifact hashes:

```text
OR1K_ARTIFACT_HASHES_PASS 25
MANIFEST_SHA256 70d36f2e90782fc32875a1d7ec735a43bc6a3b981edb95be4c9137f1504fd170
GHIDRA_OR1K_LISTING_PASS 24
LANGUAGE OpenRISC:LE:32:hypothesis
CUSTOM_BARRIER 0xc4
```

Следующее различающее исследование — ограниченные entry-prefixes
трёх payload с остановкой на vendor operations и неоднозначном потоке.
Работающий decoder снимает инструментальный блокер только для subset;
полный анализ DSP этим не закрыт.

## Карта выбранных entry-prefixes трёх payload

Последующий разбор `yi-arm-analysis` выполнен через `PseudoDisassembler`
в том же hypothesis language. Orccode открыт read-only, две другие
копии импортированы в отдельные проекты без автоанализа. Все шесть
headless-проходов завершились с кодом 0. Ниже только file offsets.

| Payload | Vector → target | Обычный prefix | Граница |
|---|---|---|---|
| orccode | `0 → 98` hex | показанный выше цикл | `b8` branch; отдельно fallthrough `c0` ori, `c4` cust8 |
| orccode | `8 → 20c` hex | нет | cust5 на entry |
| orccode | `10/18/20/28/30/38 → 298/324/3b0/43c/4c8/554` hex | нет | cust5 на каждом entry |
| orcme | `0/8/10/18 → 2c/bc/14c/1dc` hex | по 32 addi `rD,r0,0`, rD=0..31 | cust1 на `ac/13c/1cc/25c` |
| orcmdxf | те же четыре пары | такой же addi prefix | cust4 на тех же offsets |

Назвать addi гарантированным обнулением нельзя: vendor-свойство `r0=0`
не доказано. Единственная memory-reference инструкция в показанном
обычном prefix orccode — `sw 0(r21),r19`; фактический адрес и эффект
не наблюдались. В остальных двух prefixes memory-reference до барьера нет.

**Уточнение:** ранее отмеченное слово lwz после `+0x20c` не является
подтверждённым продолжением: уже на entry стоит cust5. За непрозрачными
операциями семантический путь не продолжался, как если бы они были nop.

Артефакты:
`F:\TEMP\opencode\yi-preserved-20261219\or1k-routines-20261219-171940\`.
Сохранены `OrcPrefix.java`, decoder/vector logs, `raw-validation.txt`,
`paths.txt` и manifest. Координатор прочитал скрипт и проверил все
21 artifact hashes; SHA-256 manifest:
`b911a0bf78a40a9485a18dc99f2834a509ef5ad53ade3e9065d1db39cf476aa5`.
Отчёт raw-сверки: orccode 35, orcme 140, orcmdxf 140 экспортированных
инструкций/slots, расхождений 0. Это включает повторные точки,
а не уникальное покрытие.

Скрипт ограничивает каждый prefix 80 инструкциями и останавливается
на custom, недекодируемом слове или переходе после предполагаемого slot.
Достигнут различающий результат: generic subset пригоден для коротких
prefixes, но vendor operations сразу ограничивают большинство входов.
Полный DSP control-flow и vendor semantics остаются открыты.

## Exact-corpus cust5 `f3e01009`

[Свидетельство этапа](evidence/dsp-cust5-f3e01009-20261219.md): для
`mask=0xffffffff`, `value=0xf3e01009` найдены шесть совпадений в orccode
на `0x298/0x324/0x3b0/0x43c/0x4c8/0x554`; по переданному результату
независимый `yi-verifier` подтвердил число и хеш источника. Из 35 слов
шести блоков различаются только `+4`, `+0x80`, `+0x88`; на `+0x84`
во всех raw `00 48 00 44` (`LE32 0x44004800`) не декодирован.
Проверены 246 decoded instances без raw mismatch и 12 undecoded instances;
это не уникальное покрытие.

Гипотезы переключения bank/special state и внешнего управления без
изменения видимых GPR не различены. **Семантика не восстановлена**;
наблюдения не устанавливают эффекты операции. Метод exact-corpus для этой
кодировки исчерпан, нужен другой офлайн-метод. Это не runtime-результат.

Уточнение прежнего `UNDECODED` на `+0x84`: [контроль `l.jr`](evidence/dsp-jr-delay-control-20261219.md)
показал, что `0x44004800` декодируется как generic `l.jr r9` с nop,
но даёт `null` с наблюдавшимся следующим branch. Отказ контекстозависим;
точная причина `null` и поведение vendor неизвестны. `applyTo=true` без
инструкции в listing не означает успех. Это не исправление и не ISA PASS.

[Сравнение моделей delay/no-delay](evidence/dsp-delay-models-20261219.md)
на 21 совпадающем слове дало соответственно 13/8 и 21/0 decoded/NULL.
Это различие инструментального контекста: no-delay неполон, link register
не адаптирован; выбор vendor ND и семантика `cust5` не установлены.

[Ограниченный CPUCFGR-аудит](evidence/dsp-cpucfgr-feature-audit-20261219.md):
из 759 102 aligned слов найден один raw кандидат чтения с совместимым
immediate, но SPR и код не идентифицированы. Reaching definitions и
использование исходным scan не исследовались; последующая ограниченная
проверка упёрлась в неизвестный `r3`, entry и `r0`. ND-цепочка не
исключена; ветка закрыта как неразличающая без выбора модели, `cust5`
остаётся неизвестным.
