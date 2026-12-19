# DSP: результаты поиска публичных материалов

## Цель и метод

По решению владельца выполнен поиск сведений, недостающих для
[DSP-декомпиляции](dsp-microcode.md): точной ISA, формата внутренних
сегментов и processor module. Источник исследовательского отчёта:
`ses_d71d04a3fffe6S1IoA011DRoeW`, 2026-12-19.
Проверялись публичные GitHub API/raw-файлы без логина; бинарники SDK
не устанавливались, прошивка наружу не передавалась.
Google/browser-проверка завершена отдельно, результаты приведены ниже.
Обычный websearch вернул HTTP 403, SearXNG — degraded search;
это не помешало browser-поиску и чтению первичных страниц.

## Проверенные исходники родственного SDK

Репозиторий `hello/kasa`, commit
`762398dc7ceff508a4ac834ff93b14955d802328`.
Это **родственный S2L-код, не точный SDK YI Z16**.
Публичная доступность не равна открытой лицензии: прочитанные файлы
содержат ограничительную лицензионную шапку Ambarella.
Здесь сохранены ссылки и фактическое сопоставление, не копия SDK.

1. [dspfw.h](https://github.com/hello/kasa/blob/762398dc7ceff508a4ac834ff93b14955d802328/ambarella/amboot/include/dsp/dspfw.h#L33-L58):
   схема header на 512 байт, до 8 ucode entries; entry — offset,
   size и имя 24 байта, stride 32. Координатор отдельно прочитал raw URL
   и подтвердил эти определения.
2. [host_dspfw.c](https://github.com/hello/kasa/blob/762398dc7ceff508a4ac834ff93b14955d802328/ambarella/amboot/src/bld/dsp/host_dspfw.c#L169-L198):
   упаковка имён/размеров/смещений; [отдельный участок](https://github.com/hello/kasa/blob/762398dc7ceff508a4ac834ff93b14955d802328/ambarella/amboot/src/bld/dsp/host_dspfw.c#L417-L456)
   использует `default_binary.bin` для IDSP-конфигурации.
3. [gen_fastboot_ucode.c](https://github.com/hello/kasa/blob/762398dc7ceff508a4ac834ff93b14955d802328/ambarella/app/utility/dsp_tool/arch_s2l/gen_fastboot_ucode.c#L59-L130):
   копирование IDSP-данных в default binary по параметризованным offsets.
   Это не доказательство, что весь default binary является кодом.
4. [load_ucode.c](https://github.com/hello/kasa/blob/762398dc7ceff508a4ac834ff93b14955d802328/ambarella/app/utility/dsp_tool/load_ucode.c#L55-L135)
   и [iav_ucode_ioctl.h](https://github.com/hello/kasa/blob/762398dc7ceff508a4ac834ff93b14955d802328/ambarella/include/iav_ucode_ioctl.h#L39-L95):
   контракт Linux `/dev/ucode`, информация о файлах/области и запрос
   update ucode. Координатор отдельно прочитал header: enum различает
   S2E и S2L, что не подтверждает одинаковый ABI.
5. [S2L dsp_arch.c](https://github.com/hello/kasa/blob/762398dc7ceff508a4ac834ff93b14955d802328/ambarella/amboot/src/bld/dsp/s2l/dsp_arch.c#L89-L173):
   раздельное использование default binary, ORCCODE и ORCME областей.
   Адреса и аппаратные регистры S2L не переносятся на целевой S2E-контекст.

### Отличие от целевого образа

В локальном DTB/docs зафиксирован S2E-контекст (`ambarella,s2e`,
Cortex-A9, Linux 3.10.71); это не независимо прочитанный chip ID.
Найденный SDK использует S2L и Linux 3.10.104.
Целевой DSP-контейнер уже доказан raw и RTOS-reader:
name[64], size/offset, stride `0x4c`, count 4.
**S2L dspfw.h со stride 32 и name[24] не является его parser.**
Один лишь marker `AMBA_A6` этого различия не снимает и ISA не определяет.

## Поиск ISA / disassembler

По переданному отчёту GitHub repository search:

| Запрос | Результат |
|---|---|
| [Ambarella disassembler](https://github.com/search?q=Ambarella+disassembler&type=repositories) | 0 repositories |
| [Ambarella Ghidra](https://github.com/search?q=Ambarella+Ghidra&type=repositories) | 0 |
| [orccode disassembler](https://github.com/search?q=orccode+disassembler&type=repositories) | 0 |
| [ORC DSP ISA](https://github.com/search?q=ORC+DSP+ISA&type=repositories) | Один нерелевантный результат: LLVM ORC JIT / SHARC |

Это поиск репозиториев, не всего кода, не закрытых материалов
и не доказательство отсутствия документации.

В [официальном дереве Ghidra Processors](https://github.com/NationalSecurityAgency/ghidra/tree/795a611813042edadcb77ecf783d031cae70b24d/Ghidra/Processors)
на указанном commit не найдены каталоги Ambarella/ORC.
Это проверка имён каталогов, не всех процессоров под другими именами.
В `hello/kasa` выборочно просмотрены имена в `prebuild`,
`prebuild/ambarella`, `build/bin`, `include/arch_s2l`;
по ним ISA/assembler toolchain не установлен. Полное содержимое SDK
не исследовалось; рекурсивный API tree был усечён.

## Вывод

Найдены проверяемые сведения о **контейнере аналога и загрузке**.
Не найдены подтверждённая таблица ORC-инструкций, точный processor ABI,
подходящий Ghidra module или DSP ELF/map целевой версии.
Это не разрешает импортировать ucode как ARM/OpenRISC/LLVM ORC.
Блокер внутренней DSP-декомпиляции пока остаётся; ссылки позволяют
сравнивать только явно описанные интерфейсы.

## Google/browser: официальная модель и другие loader-аналоги

Источник: `ses_d71d07cf1ffeYKx1CK7oUTTTnI`, страницы просмотрены
19.12.2026. Поиск Ambarella/ORC/instruction, orccode/Ghidra/SLEIGH,
orcmdxf/orcme не дал подтверждённой ISA или совместимого processor module.
Это ограниченный результат запросов, не утверждение о всех источниках.

1. [Официальная спецификация YI 4K](https://api.yitechnology.com/yi-4k-action-camera-specs)
   называет Ambarella A9SE, dual-core Cortex-A9 и отдельный DSP/ISP,
   а также SONY IMX377. Координатор отдельно прочитал эту страницу.
   Она относится к модели YI 4K, не называет `Z16V13L` и не раскрывает ISA DSP.
2. [OpenIPC load_ucode.c](https://github.com/OpenIPC/firmware/blob/d6783f385461b2fd6d98c99ca4a217d3797d7607/general/package/legacy/ambarella-osdrv-s3l/src/load_ucode.c)
   — MIT-исходник **S3L**: `/dev/ucode`, информация драйвера о файлах/offsets,
   mmap и загрузка. Координатор отдельно прочитал raw исходник:
   структура допускает до 4 элементов, filename[24]. Это Linux loader ABI,
   не внутренний формат ORC и не подтверждённый ABI YI A9SE.
3. [OpenIPC PR 2766](https://github.com/OpenIPC/firmware/pull/2766)
   — авторское описание испытаний loader на S3L, не на YI;
   указанные там offsets не переносятся на нашу платформу.
4. [OpenIPC issue 2767](https://github.com/OpenIPC/firmware/issues/2767)
   — версии S3L microcode/SDK и ограничения совместимости.
   Даже совпадение имён ресурсов не устанавливает взаимозаменяемость.
5. [OpenIPC QEMU bench, Ambarella](https://github.com/OpenIPC/qemu-bench/blob/master/docs/ambarella.md)
   явно отделяет loader/ABI от не моделируемого DSP и видео.
6. [Insta360 Link H22 firmware research](https://github.com/schlarpc/insta360-link-firmware-re)
   перечисляет похожие ucode-имена. Это другая платформа;
   описание внешнего partition header не является спецификацией инструкций
   внутри `orccode.bin`.

Ни один источник не подтверждает ISA по `AMBA_A6`.
Совпадения LLVM ORC/OpenRISC не приняты за Ambarella ORC.
Бинарники, SDK и прошивка не загружались наружу, код источников не исполнялся.

## Ограниченная локальная проверка loader-кандидата

Координатор прочитал ровно 245 ELF из сохранённого manifest в локальном
`base-tree`, включая 36 `.ko`, и искал семь буквальных byte-строк:

```text
ELF_STRING_SCOPE 245 READ_ERRORS 0
/dev/ucode         MATCH_FILES 0
UCODE_GET_INFO     MATCH_FILES 0
UCODE_GET_VERSION  MATCH_FILES 0
orccode.bin        MATCH_FILES 0
orcme.bin          MATCH_FILES 0
orcmdxf.bin        MATCH_FILES 0
default_binary.bin MATCH_FILES 0
```

Это **не доказательство отсутствия ioctl/loader**: имена macros не обязаны
сохраняться в ELF, строки могут конструироваться, kernel/binary вне
manifest и другие хранилища сюда не входят. Прямой literal-кандидат для
сравнения S3L ABI не получен; ARM-сторона загрузки имён и destinations
в целевой RTOS уже отдельно разобрана в [DSP triage](dsp-microcode.md).
Linux-аналог нельзя подставить вместо этого доказанного RTOS-пути.

Итог поиска: найдены полезные первоисточники и уточнён A9SE-контекст,
но внутренний DSP-анализ пока не разблокирован. Нужен источник с
подтверждённой архитектурой/форматом/entrypoints конкретной версии,
а не ещё один loader другой Ambarella.

## Новый проверяемый кандидат: generic OR1K, не по имени ORC

Последующий более широкий GitHub repository search
`ghidra openrisc` нашёл
[smaeul/ghidra-or1k](https://github.com/smaeul/ghidra-or1k),
commit `e8c7b4630bc2e5b7a8195128299f47dae24bf745`, Apache-2.0.
Это generic OpenRISC 1000 processor, **не подтверждённый Ambarella module**.
Официальная [OpenRISC architecture page](https://openrisc.io/architecture.html)
содержит ссылки на спецификации ISA.

Координатор прочитал pinned
[ldefs](https://github.com/smaeul/ghidra-or1k/blob/e8c7b4630bc2e5b7a8195128299f47dae24bf745/data/languages/OpenRISC.ldefs),
[SLEIGH specification](https://github.com/smaeul/ghidra-or1k/blob/e8c7b4630bc2e5b7a8195128299f47dae24bf745/data/languages/OpenRISC.slaspec)
и [ORBIS32 definitions](https://github.com/smaeul/ghidra-or1k/blob/e8c7b4630bc2e5b7a8195128299f47dae24bf745/data/languages/OpenRISC_ORBIS32.sinc).
Module предоставляет только `OpenRISC:BE:32:default`.
По определениям opcode 0 — относительный jump с delay slot;
слово `0x15000000` соответствует nop.

В локальном `orccode.bin` первые **LE32**:

```text
00000026 15000000 00000081 15000000
000000a2 15000000 000000c3 15000000
```

Для OR1K-гипотезы первая цель — offset `0x98`. Фактические LE32 там:

```text
1ae00000 aaf78000 1a60dead aa73beef
9ea00000 d4159800 9eb50004 e435b800
```

Это основание **проверить** совместимость opcode/operands/control flow,
а не объявить всю DSP ISA установленной. Кандидат выделен по байтам
и relative target, не по сходству названий ORC/OpenRISC.
BE-модуль нельзя непосредственно применить к исходным LE32-словам;
нужен явно изолированный endian-тест и проверка ограничений semantics/ABI.
Такая проверка начата без изменения штатной Ghidra и shared RTOS.
До её результата блокер полной DSP-декомпиляции не снят.

Последующий результат: [изолированный импорт и listing](dsp-or1k-hypothesis.md)
успешны для выбранных позиций. Это рабочий инструмент для subset,
не подтверждённая полная ISA Ambarella.
Дополнительный repository search `Ambarella OpenRISC`, `Ambarella or1k`,
`Ambarella or32` дал по 0 результатов; `"ORC" "custom instruction"` —
один нерелевантный результат. Поиск не охватывает всё содержимое кода.
В pinned SLEIGH `cust1..cust8` — непрозрачные p-code operations:
vendor-определений поведения, SPR и DSP code base этим поиском не получено.
