# DSP uCode: контейнер, ARM loader и блокер ISA

## Установлено

Источник read-only triage: `ses_d71f9cb07ffeOyV618B1iIQAqc`.
Файл `_part_dsp.a9s` из
`F:\TEMP\opencode\yi-preserved-20261219\marked-container-build-20261219\parts`:
4038656 байт, SHA-256
`9b56d1d2cf3bfddc3da06d4d0b7e26543f23708369e1bd13c1afac30c8edea73`.
`file` сообщает `data`, metadata `.a9h`: `DSP uCode`, `mem_addr=0`.
Это metadata упаковщика, не DSP entry или code base.

Контейнер использует подтверждённый [ROMFS-каталог](romfs.md):
count по `+4`, записи с `+8`, stride `0x4c`, name[64],
LE32 size/offset/неклассифицированное поле.
Координатор независимо прочитал все четыре записи, проверил file hash,
bounds/non-overlap и сохранил [CSV с хешами payload](evidence/dsp-resources-20261219.csv):

| Ресурс | Offset | Размер | End exclusive |
|---|---|---:|---|
| `orccode.bin` | `0xa000` | 3036411 | `0x2ef4fb` |
| `orcme.bin` | `0x2ef800` | 473660 | `0x36323c` |
| `orcmdxf.bin` | `0x363800` | 150760 | `0x3884e8` |
| `default_binary.bin` | `0x388800` | 332480 | `0x3d9ac0` |

```text
DSP_RESOURCES_RAW_PASS 4 BOUNDS_OVERLAPS 0
DSP_CSV_SHA256 2f7ed8a450ab52fccdebe1a443d8befda4a1f721b68e7cf41fd610339dd95a80
```

Offsets кратны `0x800` в этой сборке.
Первые три имеют похожий восьмибайтный рисунок начала, смысл не установлен.
`AMBA_A6` в четвёртом — строковый маркер, не определение ISA.
Строки `ME0-DSP: started`, `MDXF0-DSP: started`,
`VOUT-A: configure display section` указывают на назначение, не
доказывают выполнение или кодирование инструкций.
Шифрование не установлено и не исследовалось.

## ARM-сторона загрузки

RTOS exact marked raw
`38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`,
ARM LE v7, mapped `a0100000–a0824f67`, identity Ghidra подтверждена.

`App_boot_Manager` на `a0187b9c` вызывает `a029a824`.
Она копирует четыре имени из `a05adc28`, stride `0x28`.
`a029a878 → a02c6c5c` задаёт destination pointers:

| Имя | ARM-visible destination |
|---|---|
| `orccode.bin` | `a1b00000` |
| `orcme.bin` | `a1f80000` |
| `orcmdxf.bin` | `a2000000` |
| `default_binary.bin` | `a2080000` |

Это **не доказанные DSP virtual/code base или entrypoints**.
`a029a8b4 → a04839c0` запрашивает размер ресурса; при size>0
`a029a8e0 → a0483a10` получает name, offset 0, size, destination,
timeout argument 5000. Read result на этом callsite перед журналом
не проверяется. При неположительном size существует отдельная ветвь
с именами `c:\uCode\...`; доступ к носителю не выполнялся.

Ghidra repro: `get_program_info`; xrefs `a05adc28`;
decompile `a029a824`, `a02c6c5c`; disassemble `a029a824`.
См. отдельно [ARM receive/dispatch](dsp-messages.md):
это документация интерфейса, не внутренностей DSP microcode.

## Что препятствует завершению DSP-декомпиляции

В установленной Ghidra 12.2 агент проверил `.ldefs` в Processors
и имена классов 208 JAR: совпадений `Ambarella/orccode/orcme/s2e`
не найдено. Стандартные BinaryLoader/ElfLoader присутствуют.
Это проверка установленного дерева, не доказательство отсутствия
внешнего расширения или всех возможных форматов.

Не установлены ISA, внутренние code/data-сегменты и адреса исполнения
этих конкретных версий ресурсов. Поэтому импортировать их как ARM
и выдавать полученные инструкции за анализ нельзя.
Для обоснованного продолжения нужны:

1. Vendor-описание формата `orccode/orcme/orcmdxf` соответствующей версии:
   headers, сегменты, offsets/размеры и architecture marker.
2. Спецификация соответствующего DSP/ORC core и версии ISA либо
   подтверждённый Ghidra processor/SLEIGH module.
3. Карта ARM staging buffers → DSP code/data spaces и entrypoints;
   vendor ELF/symbols/map или документированные relocations, если есть.

Это конкретный блокер **полного** анализа прошивки. Каталог и ARM loader
разобраны; внутренний DSP код остаётся opaque. Физические действия,
дешифрование, поиск ключей или обходы защит не выполнялись.

Попытка найти публичное описание через доступные search-инструменты:
обычный websearch завершился HTTP 403; SearXNG по запросу
`Ambarella ORC DSP instruction set Ghidra processor orccode`
сообщил degraded search (rate limit/CAPTCHA/access denied).
Это не доказательство отсутствия публичных материалов. В доступных
локальных артефактах нужных ISA/format/entrypoint сведений не найдено;
следующий проверяемый вход — SDK/документация либо подтверждённое расширение.

По последующему поручению владельца выполнен Google/browser и
GitHub-поиск: [источники и результаты](dsp-public-sources.md).
Официальная YI-страница подтверждает A9SE для YI 4K;
S2L/S3L источники описывают loader и аналоги контейнеров, не нашу DSP ISA.
Подтверждённый decoder/processor module пока не найден.
Успешное чтение публичных источников не снимает технический блокер.

Позднее найден [generic OR1K-кандидат](dsp-public-sources.md#новый-проверяемый-кандидат-generic-or1k-не-по-имени-orc).
В ucode есть проверяемая последовательность LE32 jump/nop и
согласованная первая цель по OR1K-гипотезе. Начаты независимая raw-проверка
и сборка decoder для отдельной временной среды. Это не утверждение,
что generic OpenRISC полностью описывает Ambarella DSP, его адреса или ABI.

Выборочная [raw-проверка OR1K-гипотезы](dsp-or1k-hypothesis.md)
дала 16/16 LE jump/nop matches против 0/16 BE и согласованный первый цикл.
Это снимает препятствие для **эксперимента с subset decoder**,
но не доказывает vendor custom-операции, точную revision или DSP memory map.
