# DSP-02: парное сравнение `cust1`/`cust4` — OPEN

## Выбранная гипотеза и метод

Для точного LE32 слова `0x700203e7` (`mask=0xffffffff`, generic
`cust1`) проверялась **гипотеза**: его эффект эквивалентен эффекту
`0x7c0203e7` (generic `cust4`) в соответствующей точке другого DSP
payload. Это не определение операндов или утверждение, что эти слова
являются инструкциями в реальном исполнении. Новый метод — сравнение
соответствующих raw-префиксов *двух разных payload*, а не повторение
exact-corpus `cust5` или сравнения delay/no-delay.

Источник: `_part_dsp.a9s` из
`F:\TEMP\opencode\yi-preserved-20261219\marked-container-build-20261219\parts`,
SHA-256 `9b56d1d2cf3bfddc3da06d4d0b7e26543f23708369e1bd13c1afac30c8edea73`.
Использованы `orcme`, container offset `0x2ef800`, размер 473660,
SHA-256 `2fcef2875413c8da1ec66e5a94118262454c14ee09525c8f767234634332d381`;
и `orcmdxf`, offset `0x363800`, размер 150760, SHA-256
`bc4fe432b6b4079341dda3b0cd8cc40db49c234d4efd89afc4c160e2e107ecda`.
Адреса ниже — offsets внутри payload, не DSP runtime VA.

Скрипт `compare_prefixes.py` в
`F:\TEMP\opencode\yi-preserved-20261219\dsp02-completion-20261219\`
проверяет хеши контейнера и обоих payload, затем печатает raw слова
четырёх диапазонов `[0x2c,0xbc)`, `[0xbc,0x14c)`,
`[0x14c,0x1dc)`, `[0x1dc,0x26c)`. Вывод сохранён в том же каталоге
как `prefix-comparison.txt`. Команда:

```powershell
python 'F:\TEMP\opencode\yi-preserved-20261219\dsp02-completion-20261219\compare_prefixes.py'
```

SHA-256 скрипта:
`6cf0e66d6f0c57401b68ecfafbc81e0a077c7f75b03e73f32f4ffc48cce64c8`.
SHA-256 сохранённого вывода:
`6553a98a6e86edefab84bc717f24fdaea2f12414384c1996c50e183ecdb9b187`.

## Наблюдение

В каждом из четырёх диапазонов первые 32 слова у обоих payload совпадают;
за ними следуют три различающиеся пары:

| Payload offsets | orcme raw → LE32 | orcmdxf raw → LE32 |
|---|---|---|
| `ac`, `13c`, `1cc`, `25c` | `e7 03 02 70` → `700203e7` | `e7 03 02 7c` → `7c0203e7` |
| `b0`, `140`, `1d0`, `260` | `e7 03 04 70` → `700403e7` | `e7 03 04 7c` → `7c0403e7` |
| `b4`, `144`, `1d4`, `264` | `e7 03 06 70` → `700603e7` | `e7 03 06 7c` → `7c0603e7` |

Следующее слово каждой пары диапазонов также различается, соответственно
на `b8`, `148`, `1d8`, `268` (см. полный raw-вывод). Разность в
выбранной паре слов — `0x0c000000`; равенство остальных битов не
устанавливает их роль как операндов. Уверенность в приведённом **raw**
сопоставлении высокая при условии идентичности проверенных хешей; это
только четыре выбранных диапазона, не доказательство полного сходства
payload или допустимого execution path.

## Результат и блокер

Эквивалентность эффектов ни установлена, ни опровергнута: одинаковый
контекст совместим как с одинаковыми, так и с разными vendor-эффектами.
Различие следующего слова не является контрпримером эквивалентности,
поскольку назначения payload и управление после custom неизвестны.
В частности, из этих данных нельзя установить operands, GPR, flags,
memory или control effects, `r0=0`, delay model и runtime-достижимость.
Generic имена `cust1`/`cust4` — классификация кандидата OR1K, не vendor ISA.

Дополнительный поиск `Ambarella ORC DSP instruction set opcode custom
processor` через SearXNG вернул нерелевантные результаты с предупреждением
о rate limit/CAPTCHA; обычный websearch вернул HTTP 403. Это не
доказательство отсутствия публичной спецификации. Нового первичного
vendor-описания эффектов не получено.

**OPEN:** буквальный критерий DSP-02 не выполнен. Для этой гипотезы
недостаёт различающего источника, связывающего точные кодировки с
наблюдаемым или документированным состоянием до/после; только парное
сравнение raw такого связывания не даёт. Ни firmware, ни инструкции не
исполнялись; устройств и защитных или криптографических механизмов не
касались.

## Продолжение: поиск первичного ORC toolchain source

19.12.2026 выполнен ограниченный поиск через публичные HTTP API и адресные
деревья GitHub, без GitHub MCP, скачивания SDK/архивов и исполнения
стороннего кода. Запросы, статусы, SHA-256 и тела ответов сохранены в
`F:\TEMP\opencode\yi-preserved-20261219\dsp02-completion-20261219\toolchain-catalog\`:
`requests.json`, соответствующие `*.response` и отдельный
`tool-observations.txt`. Скрипт запросов — в родительском каталоге
`fetch_toolchain_catalog.py`, SHA-256
`2b4be5fc91bad6f0fa3d4d14c05978b2d83a4407414c18e21950ff0240f4e0a8`;
`requests.json` SHA-256
`ecd26b4c5bb1f07709bfad2d848900ca5e3c0d2005d366cb087bab8e962d148c`.

* GitHub repository search `ambarella sdk` вернул четыре записи, включая
  [`hello/kasa`](https://github.com/hello/kasa), описанный как SDK/kernel.
  Поиск репозиториев `ambarella binutils` и `ambarella orc` вернул
  по нулю результатов; это поиск по метаданным репозиториев, **не**
  полнотекстовый поиск их исходников.
* В `hello/kasa` с commit
  [`762398dc7ceff508a4ac834ff93b14955d802328`](https://github.com/hello/kasa/commit/762398dc7ceff508a4ac834ff93b14955d802328)
  получены нерекурсивные деревья root, `ambarella`, `ambarella/build`,
  `ambarella/build/bin`, `ambarella/prebuild` и
  `ambarella/prebuild/ambarella`. В просмотренных уровнях нет таблицы
  ORC opcode; не все поддеревья проверены, отсутствие во всём SDK не
  утверждается. Файлы чужого SDK не загружались.
* У [`widgetii/ambarella-s3l-builder`](https://github.com/widgetii/ambarella-s3l-builder/tree/f8f3233c475990c93341f0a1c9e278bf4a037965)
  прочитаны root metadata, Dockerfile и `ubuntuToolChain`. Последний
  явно именует `linaro-armv7ahf-2015.11-gcc5.2`; это свидетельство
  ARM toolchain для данного builder, **не** ORC assembler или ISA.
  Архив не скачивался и скрипт не запускался.
* GitHub code-search запрос по `orc-opc.c` вернул HTTP 401
  `Requires authentication`; три запроса grep.app вернули HTTP 429.
  Некоторые последующие GitHub repository searches вернули HTTP 403.
  SearXNG по точному запросу о binutils сообщил degraded search. Тела и
  адреса запросов либо текст ошибки зафиксированы в каталоге; эти ошибки
  не означают, что искомых исходников не существует.

**Итог продолжения — OPEN.** Первичный открытый vendor ORC assembler,
opcode table или ISA с mask/value и эффектами выбранного `0x700203e7`
не найден. Идентификация generic OpenRISC custom class не восполняет
этот пробел; гипотеза из предыдущего раздела не различена.

## Продолжение: полные деревья ещё не просмотренных SDK-подкаталогов

Координатор запросил рекурсивные Git trees `include`, `packages`,
`prebuild`, `build` того же `hello/kasa` commit
`762398dc7ceff508a4ac834ff93b14955d802328`. Это новое покрытие
деревьев, а не повтор прежнего нерекурсивного просмотра.
Получены HTTP 200 и `truncated=false` для всех четырёх ответов:

| Поддерево | Число entries | Лексические кандидаты ISA/toolchain |
|---|---:|---|
| include | 32 | 0 |
| packages | 208 | 0 |
| prebuild | 7907 | 4, только пути Perl Opcode и Python opcode |
| build | 117 | 0 |

Проверяемый matcher:
`(^|[/_.-])(orc|or1k|openrisc|opcode|binutils|toolchain|assembler|isa)([/_.-]|$)`,
без учёта регистра. Путевые совпадения Perl/Python не являются vendor
ORC ISA evidence; содержимое этих файлов не скачивалось.
Отсутствие лексического совпадения не доказывает отсутствия определения
под другим именем. Исследовано 8264 entries в выбранных поддеревьях,
не весь SDK и не все публичные источники.

Первичные ответы, URL, HTTP-коды, SHA-256 ответов и сводка сохранены в
`F:\TEMP\opencode\yi-preserved-20261219\dsp02-completion-20261219\source-tree-followup\`:
`*.response.json`, `powershell-results.json`, `fetch-trees.ps1`.
Команда воспроизведения:

```powershell
& 'F:\TEMP\opencode\yi-preserved-20261219\dsp02-completion-20261219\source-tree-followup\fetch-trees.ps1'
```

Первоначальный Python-клиент остановился на
`SSL: CERTIFICATE_VERIFY_FAILED`; его `results.json` и
`fetch-trees-python.py` сохранены отдельно. PowerShell использовал
обычную системную проверку TLS: сертификаты не игнорировались.
Webfetch к recursive root tree также вернул `Unable to fetch`; этот
неуспех не используется как отрицательное свидетельство о составе SDK.

**Конкретный оставшийся блокер:** в проверенных tree paths не найден
кандидат первичного vendor assembler/opcode/ISA определения выбранного
`0x700203e7`; нет источника, связывающего эту кодировку с operands и
register/flags/memory/control effects либо различающего гипотезу
эквивалентности `0x7c0203e7`. Нового семантического evidence нет.
DSP-02 остаётся **OPEN**, критерий не ослаблен. Никакой код SDK,
прошивка или DSP-инструкции не исполнялись.

## Продолжение: отдельные root-поддеревья external и binary

Проверены ещё не исследованные деревья того же pinned commit:

| Поддерево / tree SHA | HTTP | truncated | entries | Кандидаты по прежнему matcher |
|---|---:|---|---:|---:|
| external / `d594375fb9c0510d8c9676a7e350c31a9f9df94f` | 200 | false | 1919 | 0 |
| binary / `be110ef09cf118ad93a87cf0166abbc4a300cb1a` | 200 | false | 1 | 0 |

Дополнительно просмотрены непосредственные root entries сохранённых
ответов: `external` содержит только поддерево `busybox`
(`7ab90ebba092337118e356bf9147241c9a6a93ff`); `binary` — один blob
`s2l_ipcam_config.bin` (`625f6e0b3c39ee64387fdb2b2a02f922211b75bf`).
Содержимое blob не скачивалось и не исполнялось. Это не vendor ISA
определение и не свидетельство эффектов `0x700203e7`.

В `source-tree-followup` сохранены `external.response.json`,
`binary.response.json`, `external-results.json` и новый
`fetch-external.ps1`. Последний воспроизводит только эти два запроса,
не повторяет предыдущие четыре дерева. SHA-256 ответов:

* external: `df841645ee911b717effde7cd1eba7eba91a0f2e1ceb75d4bd0953665a4ac03f`;
* binary: `2f20df2af3b3b291d8173f505ad9248cff70f40f3e0066da552ac13a6f66b14b`.

Результат — ещё 1920 metadata entries без подходящего toolchain/ISA
кандидата. Глобальное отсутствие исходников не утверждается. Конкретный
семантический блокер прежний: нет первичного определения эффектов выбранной
кодировки или различающего свидетельства её эквивалентности/неэквивалентности
`0x7c0203e7`. **DSP-02 остаётся OPEN**; этот поиск статус не повышает.

## Продолжение: первичное CGEN-описание OpenRISC binutils

Новый источник — `openrisc/binutils-gdb`, branch `or1k`, pinned commit
`c7c6e55b60b072cdcc5c3fc27164b890a0f34520`, не Ambarella toolchain:
[cpu/or1korbis.cpu](https://github.com/openrisc/binutils-gdb/blob/c7c6e55b60b072cdcc5c3fc27164b890a0f34520/cpu/or1korbis.cpu).
`or1k.cpu` включает этот файл на строке 102. Первичные исходники
`or1k.cpu`, `or1kcommon.cpu`, `or1korbis.cpu`, commit/repository metadata,
URL/HTTP/SHA-256 manifests `or1k-primary-results.json`,
`orbis-primary-results.json` и два `fetch-*-primary.ps1` сохранены в
`source-tree-followup`. Все пять HTTP-запросов вернули 200.
Исходники не исполнялись и assembler не собирался.

Точные точки `or1korbis.cpu`:

* Строка 32: `f-opcode` задаётся как поле с началом 31 и шириной 6.
* Строки 165/168 задают `CUST1=#x1c`, `CUST4=#x1f`.
  Для слов `0x700203e7` и `0x7c0203e7` маска класса `0xfc000000`
  даёт соответственно `0x70000000` и `0x7c000000`.
* Строки 1234–1243 задают generic `cust-insn`: syntax без operands,
  encoding `OPC_CUSTn + (f-resv-25-26 0)`, semantic body `(nop)`.
  Строки 1247–1254 инстанцируют восемь generic инструкций.
  Следовательно, нельзя приписывать vendor effects выбранному слову
  по этому `(nop)`: низшие 26 бит выбранного слова равны `0x203e7`,
  не нулю, и этот источник не определяет их Ambarella-смысл.

Это положительное первичное свидетельство **границы generic модели**,
не доказательство vendor NOP или эквивалентности выбранных custom слов.
Generic классификация старших шести бит подтверждена источником;
операнды и effects Ambarella не восстановлены. Семантическая гипотеза
первого раздела по-прежнему не различена, **DSP-02 OPEN**.

## Продолжение: новый ORC/toolchain-кандидат cbuild-ng

Новый SearXNG-запрос `"Ambarella" "ORC" "compiler"` вернул среди
пяти результатов `https://github.com/lengjingzju/cbuild-ng`.
Остальные результаты — словари, общие обсуждения и AWS ORC storage —
не ISA-источники. Поисковик сообщил `brave: too many requests`,
`duckduckgo: CAPTCHA`, `wikidata: access denied`.
Результат поиска служил только указателем кандидата.

Через обычные публичные HTTP-запросы получены metadata и полный
Git tree pinned commit `128ac78e0d68b395d1bcc253bda1dc2f53e5629a`:
762 entries, `truncated=false`, HTTP 200. Среди путей действительно есть
`oss/tools/toolchain/orc/mk.deps`; прочитан этот файл по pinned URL:

`https://raw.githubusercontent.com/lengjingzju/cbuild-ng/128ac78e0d68b395d1bcc253bda1dc2f53e5629a/oss/tools/toolchain/orc/mk.deps`

Файл прямо указывает:

```text
HOMEPAGE = https://gstreamer.freedesktop.org/modules/orc.html
DESCRIPTION = Library of Optimized Inner Loops Runtime Compiler.
VERSION = 0.4.44
SRC_URL = https://gstreamer.freedesktop.org/data/src/orc/$(SRC_NAME)
```

Следовательно, **конкретный ORC package этого кандидата — GStreamer
Optimized Inner Loops Runtime Compiler, не Ambarella DSP ORC toolchain**.
Это доказанное исключение ложного совпадения имени, а не семантический
контрпример для инструкции `0x700203e7`. Наличие в README коммитов
автора с адресом `@ambarella.com` не делает generic build repository
первичным определением vendor ISA.

В `source-tree-followup` сохранены `cbuild-{repository,commit,tree}.json`,
`cbuild-README.md`, `cbuild-orc-mk.deps`, manifests `cbuild-results.json`,
`cbuild-orc-result.json`, воспроизводимые
`fetch-cbuild-candidate.ps1` / `fetch-cbuild-orc.ps1`.
Все пять HTTP-ответов — 200. SHA-256 файла ORC recipe:
`cf43bf3b8238dceeec2444a21e6cc0cc14c45795082682443be2de1de9971edb`.
Recipe, SDK, компилятор и target-код не исполнялись.

**Блокер сохраняется:** первичное vendor-определение operands/effects
выбранной кодировки не получено; проверенный новый toolchain-кандидат
не относится к нужной ISA. **DSP-02 OPEN**, статус плана не повышается.

## Продолжение: официальный vendor-каталог и Developer-Zone

Новый источник — официальный публичный каталог
`https://api.github.com/orgs/Ambarella-Inc/repos?type=public&per_page=100&page=1`.
Получено HTTP 200, 21 публичный репозиторий; ответ содержит меньше
`per_page=100`, дополнительная страница не требовалась. По именам и
описаниям ISA/ORC toolchain не обозначен, но это не исключает вложенные
материалы в произвольно названных репозиториях.
Репозиторий управления кибербезопасностью не исследовался.

Из ещё не проверенных vendor-источников выбран
`Ambarella-Inc/Developer-Zone` (default branch `main`).
Запрос `https://api.github.com/repos/Ambarella-Inc/Developer-Zone/commits/main`
вернул **HTTP 409**, тело:

```json
{"message":"Git Repository is empty.","documentation_url":"https://docs.github.com/rest/commits/commits#get-a-commit","status":"409"}
```

Это конкретный отрицательный результат для **этого публичного
репозитория в момент запроса**, а не вывод об отсутствии документации
у производителя или в других источниках. Commit, ISA и toolchain-файлы
из пустого репозитория не получены. Авторизация не запрашивалась.

Сохранены `vendor-repositories-1.json`, `vendor-catalog-results.json`,
`vendor-zone-commit.json`, `vendor-zone-results.json` и воспроизводимые
`fetch-vendor-catalog.ps1` / `fetch-vendor-developer-zone.ps1` в
`source-tree-followup`. SHA-256 тела HTTP 409:
`0ee7ecbdc5ea4744e325f2eac6e29ee99a41579cea52a07d7ecf6355cd805722`.

Дополнительный новый SearXNG-запрос `"Ambarella" "ORC" "instruction"`
дал только словари/общие страницы и уже исключённый CBuild; найденных
первичных vendor ISA материалов нет. Поисковик сообщил ограничения
Brave, DuckDuckGo и Wikidata; это ограничение поиска, не отсутствие ISA.

**DSP-02 остаётся OPEN:** новое проверенное vendor-хранилище пусто;
источник семантики выбранной кодировки `0x700203e7` не получен,
гипотеза её эффектов/эквивалентности не различена. Статус не повышен,
target или сторонний код не исполнялся.

## Продолжение: vendor DSP packaging sources в amboot

Ещё не просмотренное рекурсивное дерево `ambarella/amboot` pinned
`hello/kasa@762398dc7ceff508a4ac834ff93b14955d802328` получено по tree
`507b81c9a2df5863cb07ca520e65d4e6aa9fc990`: HTTP 200,
461 entries, `truncated=false`. DSP-кандидаты включают `include/dsp`,
host-side загрузчик, S2L command/memory headers и `piggy_dsp.S`;
список сохранён в `amboot-result.json`.

Адресно прочитаны два первичных vendor-файла:

* `ambarella/amboot/include/dsp/dspfw.h`, 61 строка:
  описывает каталог firmware payload по offsets/sizes/names и общий
  контейнерный header, **не** operands/эффекты ORC инструкций.
* `ambarella/amboot/src/bld/piggy_dsp.S`, 95 строк:
  упаковочная assembly-обёртка включает внешний blob через
  `.incbin` на строке 90. Это не DSP assembler или описание ISA;
  выбранная custom-кодировка и её эффекты здесь не определены.

В заголовках обоих файлов указан Ambarella copyright 2015 и
confidential/proprietary notice. Публичный HTTP-доступ не означает
открытую лицензию: исходники не включены в wiki, не модифицировались
и не публиковались; в wiki сохранены только ссылки, ограниченный
фактический результат и границы применимости. Этот S2L SDK не
отождествляется с точной сборкой YI 4K.

Первичные ответы, URL и SHA-256 сохранены локально в
`source-tree-followup`: `amboot-tree.json`, `amboot-result.json`,
`amboot-include_dsp_dspfw.h`, `amboot-src_bld_piggy_dsp.S`,
`amboot-dsp-headers-results.json`, скрипты
`fetch-amboot-tree.ps1` / `fetch-amboot-dsp-headers.ps1`.
Три запроса завершились HTTP 200; raw bytes не исполнялись.

**Ограниченный отрицательный результат:** два проверенных vendor
DSP packaging файла не являются ISA/toolchain-определениями. Эффекты
`0x700203e7` не получены; другие найденные файлы этим не исключены.
**DSP-02 OPEN**, критерий и статусы плана не менялись.

## Продолжение: оставшиеся amboot DSP-кандидаты, первый набор

Без повторного запроса дерева из сохранённого каталога выбраны три
новых vendor-файла pinned SDK commit
`762398dc7ceff508a4ac834ff93b14955d802328`:

| Путь под `ambarella/amboot` | Прочитанный диапазон | Установленное содержание / ссылки |
|---|---|---|
| `include/dsp/dsp.h` | 1–107 | Host-side sensor/status API; включает `dspfw.h`, `s2l_cmd_msg.h`, `s2l_mem.h` (35–40). Объявляет init/boot/command и поиск ucode по имени (93–104). ISA/toolchain URL и определения custom operands/effects не обнаружены. |
| `src/bld/dsp/s2l/dsp_arch.c` | 1–181 | Host-side init command/message buffers и DSP boot. На 53–54 ссылается на `bopt_sync` из `dsp_bo.o_shipped`; это внешнее объектное тело, не исходное ISA-описание. На 172–176 задаёт адреса внешних ORCCODE/ORCME и стартовые регистры; это не эффекты выбранной DSP-инструкции. |
| `vif/dsp.info` | 1–50 | Version/date/load-address metadata; включает `amboot.h`. Это не assembler/ISA или ссылка на них. |

Три первичных ответа HTTP 200 и их URL/SHA-256 сохранены локально в
`source-tree-followup/amboot-dsp-candidates-results.json`; файлы
`amboot-include_dsp_dsp.h`, `amboot-src_bld_dsp_s2l_dsp_arch.c`,
`amboot-vif_dsp.info`, воспроизводимый
`fetch-amboot-dsp-candidates.ps1` находятся рядом.
Лицензионная оговорка предыдущего раздела сохраняется: исходники
не включены в wiki и не публикуются. Код и оборудование не исполнялись.

**Ограниченный отрицательный результат:** в этих трёх конкретных
файлах нет первичного определения эффектов `0x700203e7` или ссылки
на ORC assembler/ISA manual. Найденные header dependencies не
выданы за проверенные; `s2l_cmd_msg.h`, `s2l_mem.h` и оставшиеся
host loader файлы этим выводом не исключаются.
Внешний `bopt_sync` не объявляется защитным или ISA-интерпретатором
без свидетельства. **DSP-02 остаётся OPEN**, критерий не ослаблен.

## Продолжение: s2l_cmd_msg.h и s2l_mem.h

Проверены две прежде не исследованные зависимости из того же pinned
vendor SDK commit `762398dc7ceff508a4ac834ff93b14955d802328`:
`ambarella/amboot/include/dsp/s2l_cmd_msg.h` и `s2l_mem.h`.
Оба HTTP-ответа 200. Файлы, URL, SHA-256, полный результат поиска
с номерами строк и воспроизводимый `fetch-s2l-headers.ps1` сохранены
локально в `source-tree-followup`; manifest `s2l-headers-results.json`.

Метод — поиск во всём содержимом по includes, HTTP URLs, словам
ISA/toolchain/binutils/assembler/opcode/instruction/cust1..8,
ORCCODE/ORCME и двум точным hex-кодировкам. Это конечный лексический
поиск ссылок, не полный семантический аудит каждого C-поля.
Отдельно прочитаны строки 32–131 первого файла и 232–311 второго.

| Файл | Точное найденное свидетельство | Вывод в границах задачи |
|---|---|---|
| `s2l_cmd_msg.h` | Единственное совпадение matcher — include `basedef.h`, строка 39. На 82–98 определены host command/message размеры и headers; на 126–130 — command code и payload. | Это DSP host protocol, не ORC instruction encoding. ISA/toolchain URL и точных выбранных кодировок лексический поиск не нашёл. |
| `s2l_mem.h` | Include `config.h`, строка 77; ORCCODE/ORCME layout 247–275. `UCODE_DSP_INIT_DATA_PTR` задаёт offset `+0x30`, остальные найденные macros — базы областей. | Это layout внешнего microcode и init data, не custom instruction effects. Ссылка на ISA manual/toolchain в проверенном наборе признаков не найдена. |

SHA-256 сохранённых ответов:

* `s2l_cmd_msg.h`: `e746e1446cdb8282ecf53d00d1ba833d023ab64cb48d0e96f91c9cda3b6db3ce`;
* `s2l_mem.h`: `2235ca4b227f87e8ca55145362d09f8fbf07de09744419e302dec65ac38f1d65`.

`basedef.h` и `config.h` этим не объявляются проверенными ISA-источниками.
Не исключены ссылки с другими именами или неявные определения.
License notice предыдущих vendor-файлов сохраняется; исходники
не публикуются, код не исполнялся. Semantics `0x700203e7` не получена,
сравнительная гипотеза не различена: **DSP-02 OPEN**, статус не повышен.

## Продолжение: последние указанные host loader/packager файлы

Без повторного запроса каталога адресно получены новые
`ambarella/amboot/src/bld/dsp/dsp.c` и `host_dspfw.c` из того же
pinned commit `762398dc7ceff508a4ac834ff93b14955d802328`.
Первичные ответы HTTP 200 сохранены в `source-tree-followup` как
`amboot-src_bld_dsp_dsp.c` и `amboot-src_bld_dsp_host_dspfw.c`;
URL, SHA-256 и line-numbered lexical matches — в
`amboot-loaders-results.json`, воспроизведение —
`fetch-amboot-loaders.ps1`.

| Файл / точки | Свидетельство | Ограниченный результат |
|---|---|---|
| `dsp.c:34–40` | Includes `basedef.h`, `bldfunc.h`, `ambhw/rct.h`, `dsp/dsp.h`, `s2l/dsp_arch.c`. | Это зависимости host загрузчика; ORC assembler/manual не указан. |
| `dsp.c:153–159` | Поиск внешних payload по именам `orccode.bin` и `orcme.bin` и копирование в ранее описанные microcode regions. | Подтверждает использование готового microcode, но не способ компиляции или эффекты его инструкций. |
| `host_dspfw.c:34–39` | Standard C includes и `dsp/dspfw.h`. | Прямой ссылки на toolchain/ISA среди includes нет. |
| `host_dspfw.c:168–198,367–398,545–553,601–625` | Упаковка внешних binary inputs, ucode entries и header; usage задаёт output DSP binary и file lists. | Host packaging tool не превращается в DSP assembler от имени `dspfw`; выбранная кодировка не определена. |

Полный лексический scan обоих файлов по includes, HTTP URLs,
ISA/toolchain/binutils/assembler/opcode/instruction/cust1..8,
ORCCODE/ORCME/имени microcode и точным выбранным hex словам дал
только перечисленные includes и имена/копии binary inputs.
Функциональные границы packaging дополнительно найдены по именам
`fill_bin_file`, `process_bin_file`, `main` и операциям записи;
все поля и ветви packager не подвергались отдельному аудиту.
Это не исследование слабостей parser или механизмов защиты.

SHA-256:
`dsp.c = 80a91a78840589d83f4c30dba892b1a9005b387252909a3e1c49c3616f7e8566`;
`host_dspfw.c = b085e07e39e4eac8f5da9db28c80d337be10a82173dddc370577ac28b8322c99`.
Лицензионная оговорка сохраняется, исходники не публикуются, код
не собирался и не исполнялся.

**Конкретный итог:** в двух указанных vendor-файлах не найдено
определения выбранных ORC effects или ссылки на соответствующий
ISA/toolchain source; найдены только обращения к готовым `.bin`.
Это не доказывает отсутствия определения в иных источниках.
**DSP-02 OPEN**, сравниваемая семантическая гипотеза не различена.

Итоговая [сверка каталога и новых кандидатов](dsp02-source-search-ledger-20261219.md)
отделяет девять уже проверенных текстовых файлов от directory entries
и shipped object; повторный host-loader поиск не назначается.
