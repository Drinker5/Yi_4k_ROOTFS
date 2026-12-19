# DSP-02: сверка источников и предел текущего поиска

## Результат

**OPEN.** Семантическое различающее свидетельство для `0x700203e7`
не получено. Это учёт источников, не независимый аудит прошивки
и не основание менять критерий DSP-02.

## Конечная сверка amboot

Первичный каталог — `hello/kasa` commit
`762398dc7ceff508a4ac834ff93b14955d802328`, amboot tree
`507b81c9a2df5863cb07ca520e65d4e6aa9fc990`.
Скрипт `reconcile-amboot.py` сопоставил 13 ранее выбранных lexical
DSP entries с четырьмя сохранёнными fetch manifests:

| Категория | Количество |
|---|---:|
| Проверенные на ссылки текстовые файлы | 9 |
| Только directory metadata | 3 |
| Непроверенный shipped object | 1 |
| Неучтённые entries в этом выбранном списке | 0 |

Девять текстовых файлов: `dsp.h`, `dspfw.h`, `s2l_cmd_msg.h`,
`s2l_mem.h`, `dsp.c`, `host_dspfw.c`, `s2l/dsp_arch.c`,
`piggy_dsp.S`, `vif/dsp.info`. Результаты и line anchors —
в [основном evidence](dsp02-completion-20261219.md).
Host-loader/packager-проверки не повторялись.

`src/bld/dsp/s2l/dsp_bo.o_shipped` оставлен непроверенным:
это объектный binary, не первичный текст ISA/toolchain. Его
содержимое и назначение сверх найденной ссылки `bopt_sync` не
устанавливались; защитное назначение не предполагается.
Три directory entries не являются тремя новыми исходниками.

Исчерпан **этот ограниченный список текстовых DSP-кандидатов как
источник прямых ISA/toolchain-ссылок**. Не исчерпаны все файлы SDK
или Интернет; косвенные зависимости `basedef.h`/`config.h` не
проверены, но свидетельств их релевантности custom effects нет.

## Новые источники: проверка пригодности

* Предварительный кандидат SDK mirror `aoni-dvr/nexar_82001`:
  metadata-запрос вернул HTTP 404. Публичный источник не получен,
  наличие, vendor provenance и ISA-релевантность не подтверждены.
  По одному имени репозитория не назначается анализ его якобы исходников.
* Новый официальный кандидат `Ambarella-Inc/amba-dlr`, commit
  `e96decbf5965032c7ac1c80e9f3af5cda58ca1e8`:
  metadata/полный tree/README — HTTP 200; 379 entries,
  `truncated=false`. README определяет проект как runtime моделей,
  скомпилированных SageMaker Neo/TVM/Treelite; найденные compiler
  paths — `examples/android/tvm_compiler` и
  `container/ec2_compilation_container`. Это подтверждённый новый
  vendor-hosted compiler-related источник, но **его релевантность
  Ambarella ORC custom ISA не установлена**. Не выбран как замена
  отсутствующей ORC спецификации; model compiler не приравнивается
  к assembler выбранного DSP.

Нового достоверно релевантного первичного ORC ISA/toolchain-источника
из этих кандидатов не установлено. Следующее исследование требует
конкретного нового источника с vendor opcode/operand/effect definition,
а не повторной проверки девяти host-файлов или произвольного compiler
repository. Закрывать DSP-02 таким каталогом нельзя.

## Воспроизводимость

Durable-каталог:
`F:\TEMP\opencode\yi-preserved-20261219\dsp02-completion-20261219\source-tree-followup`.

* `reconcile-amboot.py`, `amboot-reconciliation.json`;
* `catalog-next-sdk.ps1`, `next-sdk-repo.json`, `next-sdk-results.json`;
* `catalog-vendor-toolchain-doc.ps1`, `vendor-dlr-{commit,tree}.json`,
  `vendor-dlr-README.md`, `vendor-dlr-results.json`.

Новые результаты сверены с сохранёнными HTTP responses/manifests;
никаких SDK builds, firmware/target execution или устройств.
Итог фиксированного плана остаётся 14/20 авторски, 9/20 подтверждено:
9 DONE, 5 COMPLETE_PENDING, 3 PARTIAL, 3 OPEN.

## Новый метод: compiler lowering/intrinsics, не host loader

Проверено первичное описание upstream GCC OR1K:
`gcc-mirror/gcc@3ab1fd088c4ee3fcb05fff7d025abd5f02a63a01`,
`gcc/config/or1k/or1k.cc` и `or1k.md`. Метод отличается от прежнего
CGEN opcode-table просмотра: поиск declarations intrinsics и compiler
lowering, которые могли бы задавать операнды и эффекты custom encoding.
Это upstream GCC, **не подтверждённый Ambarella vendor compiler**.

Полный лексический scan этих двух файлов по `cust1..8`, `custom`,
`intrinsic`, `builtin`, `ambarella` и двум выбранным hex словам дал:

* `or1k.cc:42` — общий include `builtins.h`;
* `or1k.cc:520` — комментарий о `__builtin_eh_return`;
* `or1k.cc:2336–2337` — `TARGET_CUSTOM_FUNCTION_DESCRIPTORS`;
* `or1k.md` — ноль совпадений.

Это обычные compiler infrastructure references, не vendor custom
instruction definitions. Не найдено mapping выбранной кодировки к
intrinsic operands или RTL effects. Вывод ограничен двумя проверенными
файлами: generic builtins и все включаемые MD-файлы не исследовались;
отсутствие vendor extension во всех возможных GCC forks не доказано.
Нельзя заменить нужную vendor семантику upstream-моделью.

Durable `source-tree-followup` содержит `gcc-or1k-commit.json`,
`gcc-or1k.cc`, `gcc-or1k.md`, manifest с URL/SHA-256 и line matches
`gcc-or1k-results.json`, воспроизводимый `fetch-or1k-compiler.ps1`.
Три HTTP-ответа 200; исходники не исполнялись и compiler не собирался.

Дополнительный новый поисковый запрос
`Ambarella ORC DSP assembler instruction set compiler toolchain`
вернул только общий IT-словарь и страницу вакансий; SearXNG сообщил
rate limit/CAPTCHA/access denied для части engines. Релевантный
vendor ISA source из этих двух результатов не получен.

**Ограниченный отрицательный результат нового метода:** в проверенных
основных upstream OR1K compiler descriptions vendor custom lowering
не найден. **DSP-02 OPEN**, критерий не выполнен, счёт плана не повышен.

## Новый vendor-источник: публичный SDK/compiler-путь Ambarella

После адресного поискового запроса
`site:ambarella.com SDK compiler developer documentation`
проверены новые официальные страницы:

* `https://www.ambarella.com/cooper/`;
* `https://www.ambarella.com/technology/`;
* `https://www.ambarella.com/developer/` — переход по найденной
  публичной ссылке, не угадывание закрытого download endpoint.

Все три HTTP-ответа 200. В script-free HTML text официальной
`technology` страница описывает compiler, создающий высокоуровневую
программу для **CVflow** из оптимизированной нейросети. Это конкретное
vendor-описание toolchain, но не определение ORC custom encoding
из выбранного payload. Нельзя приравнивать CVflow и исследуемую ISA.

Публичная developer page содержит SDK/CVTOOLS terms и ссылки на
resources/learning/support. Она не предоставляет в извлечённом
наборе ISA/toolchain text точного opcode/operand/effect определения
`0x700203e7` или `0x7c0203e7`. HTML scripts не исполнялись, формы
и лицензионные соглашения не подтверждались, SDK не скачивался.
Эти наблюдения не доказывают, что документации нет за другими
страницами или в доступе производителя.

Метод: после сохранения HTTP-текста Python HTMLParser отбрасывает
script/style content и извлекает text с ISA/toolchain/compiler/SDK
keywords, а также candidate document/support links. Это ограниченный
поиск в публичных HTML, не аудит всей платформы Cooper и не
исследование защиты портала. Без обходов авторизации.

В `source-tree-followup` сохранены `vendor-{cooper,technology,developer}.html`,
manifests `vendor-sdk-pages-results.json` и `vendor-developer-result.json`,
`vendor-sdk-pages-scan.json`, воспроизводимые
`fetch-vendor-sdk-pages.ps1`, `fetch-vendor-developer-page.ps1`,
`scan-vendor-sdk-pages.py`.

**Ограниченный отрицательный результат:** новый официальный публичный
compiler/SDK источник относится к CVflow/Cooper, но не дал определения
эффектов выбранной ORC инструкции. Его принадлежность vendor не
заменяет ISA-соответствие. **DSP-02 OPEN**, критерий не выполнен.

## Продолжение: resources/learning и конкретный public brief

`/developer/#resources` — fragment уже сохранённой страницы, а не новый
HTTP-ресурс: исходная страница не скачивалась повторно.
В ней подтверждены элементы `resources-wrap` и `resources`;
отдельная ссылка `View All` ведёт на
`https://www.ambarella.com/developer/learning/`.
Новая learning page получена с HTTP 200 и сохранена.

Script-free HTML extraction обоих документов нашёл навигацию Resources/
Learning, прежний официальный GitHub и конкретный PDF product brief.
Прямых ORC ISA/opcode/toolchain manual links среди извлечённых ссылок
нет. Слова compiler в проверенном text относятся к общим SDK terms.
Имеются search/filter/modal placeholders learning resources; их
наличие не означает, что весь динамический каталог проверен.
Страничные scripts не исполнялись, dynamic/API content не запрашивался,
формы и соглашения не подтверждались.

Конкретная public document link проверена:
`https://www.ambarella.com/wp-content/uploads/Ambarella_Amba_Dev_Kit_Product_Brief.pdf`.
HTTP 200; прочитана единственная страница PDF. Это **AMBA Developer Kit
для N1-655**, Cooper, 8 Arm A78AE cores, дата October 2026.
Указано наличие Linux/compilers/SDK, но нет определения выбранной
ORC-кодировки. Это другой документ/платформа, не основание отождествлять
ISA с YI 4K.

В `source-tree-followup` сохранены:

* `vendor-learning.html`, `vendor-learning-result.json`,
  `fetch-vendor-learning.ps1`;
* `vendor-developer-learning-links.json`, `scan-developer-links.py`;
* `vendor-devkit-product-brief.pdf`, `vendor-devkit-brief-result.json`,
  `fetch-vendor-devkit-brief.ps1`.

SHA-256 learning HTML:
`b81f33d0983b39ac712e2d1030493a953a20070e00ceec8f1062d4cea7187eb6`;
PDF:
`e934f2a0053b27d2a42a9243859846f20e36a8eb234c09bacb85f533caf3f31a`.

**Ограниченный отрицательный результат:** сохранённые публичные
resources/learning links и конкретный PDF не дали ORC instruction
effects. Динамическая часть learning не исключена из дальнейших
возможных источников. **DSP-02 OPEN**, 14/20 авторски, 9/20 подтверждено.

## Продолжение: реально отображённый dynamic Learning catalog

Предыдущая оговорка о непроверенном динамическом отображении уточнена:
официальная `https://www.ambarella.com/developer/learning/` открыта
в browser, title `Learning Center | Ambarella`.
Наблюдаемы 11 `.learning-resource-card`, все категории `blog`.
Публичный search control проверен обычным browser fill, не
программной подменой данных или результатов:

| Введённый запрос | Всего загруженных карточек | Видимых после фильтра |
|---|---:|---:|
| ORC | 11 | 0 |
| ISA | 11 | 0 |
| toolchain | 11 | 0 |
| compiler | 11 | 0 |
| пустой запрос | 11 | 11 |

Чтение публичного inline filter показало, что search фильтрует уже
загруженные карточки по `data-search`, с `indexOf(q) !== -1`.
Это не серверный полнотекстовый поиск всех документов производителя.
В сетевом наблюдении fetch-список пуст, xhr — только cookie
configuration; эти наблюдения не используются как глобальное
утверждение об устройстве сайта.

Важное уточнение прежнего метода: resource cards представлены в
сохранённом HTML, но не обычными anchor-ссылками на документы.
Их извлечение из DOM/`data-permalink` устраняет этот пробел простого
link scan. Все 11 карточек ссылаются на blog entries. Полные тексты
этих блогов и скрытые/авторизованные разделы не исследованы.

В durable `source-tree-followup` сохранены:

* `learning-browser-observation.json` — явно обозначенная транскрипция
  фактических browser tool results, не выдуманный raw HTTP response;
* `extract-learning-catalog.py`, `learning-public-catalog.json` —
  воспроизводимое извлечение исходных карточек и всех их searchable
  attributes из ранее сохранённого `vendor-learning.html`.

Локальный script подтвердил 11 карточек категории blog и те же
результаты `[0,0,0,0,11]` для пяти запросов. Browser tab закрыт.
Login, consent/agreement acceptance, modal endpoint requests и SDK
download не выполнялись; target-код и устройства не использовались.

**Ограниченный отрицательный результат:** в searchable metadata
этого загруженного публичного каталога ORC ISA/toolchain кандидаты
не найдены. Это не отсутствие документации вообще и не семантический
контрпример. **DSP-02 OPEN**, счёт плана не повышен.
