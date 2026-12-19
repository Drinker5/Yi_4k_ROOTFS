# DSP: контроль generic `l.jr` и контекста delay slot

## Источники и границы

Сохранённые артефакты измеренного офлайн-этапа:
`F:\TEMP\opencode\yi-preserved-20261219\or1k-jr-audit-20261219-173844\`.
`control-input.txt`, `control-results.txt`, `JrProbe.java`, console/Ghidra
logs, `spec.odt`, PDF и `spec-lines.txt` перечислены в `SHA256SUMS.txt`.
При сохранении этой записи пересчитаны все **10/10** файлов manifest:
совпадения, отсутствующих нет. SHA-256 manifest:
`a8a64f745eb85f4d8c171e062c60b2314e6265572f404e7f138dcaa9940e5f23`.
Хеши подтверждают идентичность локальных артефактов, не их происхождение.

Спецификация — [OpenRISC architecture 1.3 rev 1, ODT](https://github.com/openrisc/doc/blob/master/openrisc-arch-1.3-rev1.odt);
commit источника не зафиксирован и соответствие текущему удалённому файлу
не проверено. Локальный `spec.odt` имеет SHA-256
`a391e69c6d5cf4cebab4433fd1058e842dbcb7a9b31a4052c14142aace652832`.
Локальный `spec-lines.txt`, строки 3443–3492, описывает `l.jr rB`:
opcode `0x11`, адрес из регистра `rB`, один delay instruction при
неустановленном `CPUCFGR[ND]`. Generic SLEIGH из ранее
[описанного pinned модуля](../dsp-or1k-hypothesis.md#условие-не-принятое-заранее)
моделирует один delay slot; настройка целевого vendor CPU неизвестна.

## Контроль и результаты

Из [предыдущего corpus](dsp-cust5-f3e01009-20261219.md) raw `00 48 00 44`
соответствует LE32 `0x44004800`: generic opcode `0x11`, поле `rB=9`,
reserved bits нулевые — кодировка `l.jr r9`. Прежний `UNDECODED` сохраняет
факт конкретного результата того прохода, а не утверждает неподдержку opcode.

Изолированный synthetic control `controls.bin` загружен как raw в Ghidra
`OpenRISC:LE:32:hypothesis`, base 0; SHA-256 входа
`3cc3d599766178641ae244eae21fd06393ceee49df5fff05a0e0bdc1374a53df`.
`JrProbe.java` отдельно вызывает `PseudoDisassembler` и
`DisassembleCommand`, затем читает инструкцию из listing. По `paths.txt`
headless exit 0. Адреса ниже — offsets синтетического контроля.

| Offset | Первое слово / следующее слово, LE32 | Pseudo и listing |
|---|---|---|
| `0x00` | `44004800 / 15000000` | `l.jr r9` |
| `0x10` | `44004800 / 03ffff59` | `null` |
| `0x20` | `44004000 / 15000000` | `l.jr r8` |
| `0x30` | `48004000 / 15000000` | `l.jalr r8` |
| `0x40` | `1c000000 / 15000000` | `null`, отрицательный контроль |
| `0x50` | `44014801 / 15000000` | `l.jr r9`, несмотря на ненулевые reserved bits |

У `0x10` изменено следующее слово: вместо nop стоит наблюдавшаяся
кодировка branch. Само слово `0x44004800` в контроле распознаётся,
но результат зависит от контекста. Контроль с ненулевыми reserved bits
также принят decoder; поэтому его вывод не является проверкой всех
ограничений спецификации.

В listing `DisassembleCommand.applyTo` вернул `true` и для случаев с
`result=null`; в журнале присутствует статус
`Disassembler requires a start which is an undefined code unit`.
Boolean `true` сам по себе не подтверждает наличие инструкции: проверять
надо фактический `result`, в частности `null`. Точная внутренняя причина
Ghidra `null` этим контролем не установлена.

## Вывод и ограничения

Уточнение касается generic decoder, а не установленной vendor-семантики,
реальной delay-slot конфигурации, достижимости ветвей или DSP runtime.
Семантика `cust5` остаётся неизвестной; контроль не исправляет bug и не
доказывает полноту ISA. По условиям этапа ничего не ослабляли и модуль не
патчили; неизвестные команды и устройство не исполнялись.
