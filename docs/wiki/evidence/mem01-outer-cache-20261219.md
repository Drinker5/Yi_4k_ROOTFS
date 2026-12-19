# MEM-01: outer callbacks и выбранные register operations

## Результат

**PARTIAL.** Установлены начальные targets двух callbacks и их полные
leaf bodies. При сохранности этих targets callbacks только возвращают 0;
из них нельзя выводить lock, fence или аппаратное completion.
Последующее продолжение ниже нашло writer, заменяющий их на mutex/
critical-section wrappers; исходные no-op bodies не описывают post-init
путь автоматически.
Прослежен выбранный обычный outer-maintenance путь до return.
Это уточнение coherency obligation, не доказательство DSP retention.

## Идентичность и первичные артефакты

Marked RTOS `yi-localbusy-v2-2749r-marked.a9s`, size 7491432,
SHA-256 по прежней идентичности и metadata нового Ghidra export:
`38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`.
ARM LE, mapping `a0100000..a0824f67`, offset VA−`a0100000`,
metadata imageBase 0 отдельно. Stock RTOS этим не отождествляется.

Durable-каталог:
`F:\TEMP\opencode\yi-preserved-20261219\mem01-outer-cache-20261219`:

* `outer_cache_cells.py`, `outer-cache-cells.json` — data-only
  извлечение из исходного файла с offsets/raw bytes;
* `outer-callbacks.txt`, `headless-callbacks.log` — новый полный
  instruction/decompile export трёх функций.

Read-only headless на отдельном `DcfIsolated`, `-noanalysis`;
exit 0, изменения временных функций отброшены. Исходный образ,
общая CodeBrowser-база и установленная Ghidra не изменялись.
Полный ранее полученный cache-helper source повторно использован:
`mem01-shared-payload-20261219/rtos-export.txt:1645–1970` и
`mem01-completion-20261219/rtos-export-v2.txt:1924–2215`.
Это не новый экспорт тех же helper-функций.

## Callback targets: устранено предположение о lock

| Cell VA / file offset | Raw / value | Полное тело target |
|---|---|---|
| `a078c0ec` / `68c0ec` | `6c1e4aa0` → `a04a1e6c` | `a04a1e6c 0000a0e3 mov r0,#0; a04a1e70 1eff2fe1 bx lr` |
| `a078c0f0` / `68c0f0` | `741e4aa0` → `a04a1e74` | `a04a1e74 0000a0e3 mov r0,#0; a04a1e78 1eff2fe1 bx lr` |
| `a062db80` / `52db80` | `002000f0` → `f0002000` | Начальное значение controller pointer, не наблюдение устройства |

Callback entry вызывается с локальным output pointer, exit — со словом
token; **эти тела** не используют аргументы и не выполняют синхронизацию.
Их нулевой return разрешает условный normal path. Не установлено,
что runtime не меняет cells; сохранность начальных pointers — явное
условие, не доказательство отсутствия всех writers.

## Точный predicate для outer branch

Новый полный экспорт `a04a40fc..a04a41e7` показывает поиск во встроенных
и динамических 16-byte region entries. Для найденной записи он проверяет
`(attributes >> 12) & 7` и bit `attributes & 8`; выбранная запись с
`attributes=0x1060d` даёт 0 в первом выражении и ненулевой второй,
поэтому возвращает 0. Эта запись установлена прежним initializer evidence
для region `[a3100000,dc000000)`; нужна выполненная и сохранённая
инициализация и отсутствие изменения применимых entries.
Другие region classifications и неизвестные таблицы не приравниваются
к выбранной записи. Predicate не назван общей гарантией cache coherence.

## Peek: порядок register operations до обычного выхода

Обозначения: `C = [a062db80]`, `A,N` — прежние payload arguments.
При `N=0` helper возвращается. При обычном не-overflow диапазоне
выравнивает начало на 32 и задаёт inclusive end `A+N−1`.

* Если `[C+0x100]==0`, outer ветвь обходится; выполняется прежний
  L1 clean+invalidate loop с DSB. Проверяется всё слово на ноль,
  не отдельный предполагаемый enable bit.
* При ненулевом `[C+0x100]` диапазон разбивается по страницам.
  Если `a04a40fc` для выбранного участка возвращает 0, сначала
  выполняются L1 clean `c7,c10,1` и DSB.
* `a04a3b24` преобразует endpoints в PA по ранее исследованной таблице.
  При сохранных entry callback pointers нулевой callback return ведёт
  в цикл PA-команд по 32 байта, с batches до `0x200` bytes.
  Между batches вызываются exit/entry callbacks; при начальных targets
  это по-прежнему только return 0.
* Для промежуточного участка:
  `a04a2658 str r4,[r9,#0x7f0]`,
  затем `a04a2690 str 1,[r9,#0x730]`.
  Для хвоста:
  `a04a2770 str r4,[r8,#0x7f0]`,
  затем `a04a27ac str 1,[r8,#0x730]`.
  При начальном C это соответственно `f00027f0` и `f0002730`.
* Далее DSB и L1 clean+invalidate `c7,c14,1` на `a04a26ac`
  или `a04a27c8`, завершающий DSB и обычный возврат.
  Error/nonzero callback ветви не объявляются завершённым maintenance.

В этих показанных cache-helper/leaf-callback ветвях нет чтения
completion/status из `C+0x730` после записи. Это конечный факт о
данном CFG, **не** утверждение, что иной код/аппаратная шина нигде
не обеспечивает завершение. Не предполагается семантика контроллера
только по знакомым offsets; точное завершение MMIO-команд, их
serialization и hardware state являются нижней аппаратной границей
сохранённого статического ARM-пути.

Для producer-side `a049878c → a04a2038` прежний полный экспорт
показывает другой register offset `+0x770` и L1 invalidate `c7,c6,1`,
не ту же операцию, что Peek `+0x7f0` / clean+invalidate.
Эти два направления должны сохранять отдельные contracts.

## Сопоставление с Linux и оставшийся блокер

[Linux PTE/cache evidence](mem01-cachemap-20261219.md) показывает
условно non-cacheable TEX/C/B-поля выбранной userspace view.
Это не превращает RTOS callbacks в lock/completion и не доказывает
отсутствие других dirty aliases. Нужны hardware completion/visibility
contract для выданных outer commands и DSP writes, правильный порядок
доступа обеих сторон и прежнее правило producer retention/reuse.

Выдача MMIO-команды, нулевой callback return и DSB сами по себе не
засчитаны как полный межсистемный coherency contract. MEM-01 остаётся
PARTIAL. Устройства, USB/SD/сеть камеры, firmware execution и эмуляция
не использовались; независимого промежуточного аудита не было.

## Воспроизведение

`python ...\mem01-outer-cache-20261219\outer_cache_cells.py`;
для экспорта — прежний `ExportReceiverEdges.java` в
`ipc01-receiver-20261219`, read-only isolated RTOS project
`Z:\opencode\mem01-completion-20261219`, `DcfIsolated`,
`-process yi-localbusy-v2-2749r-marked.a9s`, адреса
`a04a1e6c a04a1e74 a04a40fc`. Полный invocation записан в headless log.

## Продолжение: writer callbacks и target controller init

Первый xref-only проход `outer-init-refs.txt` вернул пустые списки:
частично разобранный raw проект с `-noanalysis` не даёт полного index.
Это не отсутствие writers. Метод заменён data-only MOVW/MOVT
candidate scan и временным определением выбранных функций.
`find_outer_constants.py` / `outer-constant-candidates.json`
помечают scan как кандидаты, а не доказанный dataflow/границы.
Последующие exports устанавливают конкретные тела и записи.

### Начальные no-op callbacks не равны callbacks после init

`outer-init-candidates.txt` показывает полный `a04986e0..a0498727`:

* `a049870c` пишет `a04986b0` в `[a078c0ec]`;
* `a0498710` пишет `a0498684` в `[a078c0f0]`;
* затем `a0498714` вызывает `a03bc458(&a1a3a6d8)` и возвращает
  0/-1 в зависимости от результата. Записи pointers выполнены
  **до** проверки результата; usable sync object не следует
  из самого факта изменённых pointers.

`outer-target-init.txt` содержит caller `a04a1dbc`:
`a04a1dc0` вызывает `a04986e0`. Runtime прохождение init не
наблюдалось; это конкретный статический writer, не гарантия запуска.
Два wrapper targets также экспортированы целиком с reachable tails:

* `a04986b0`: при `[a06f22a0]==0` передаёт объект `a1a3a6d8`
  и `r1=-1` в `a03bc46c`; иначе передаёт `(2,token_ptr)` в
  `a03ca184`. В выбранном lower path видны IRQ/FIQ masking,
  exclusive sequence и DMB; другие paths содержат OS mutex handling.
* `a0498684`: при том же нулевом flag передаёт тот же объект в
  `a03bc498`; иначе `(2,token)` в `a03ca214`.

Это **не no-op bodies**, и первый раздел относится только к
исходным cells до этого writer/при их сохранности. Нельзя
обобщать его на обычный post-init payload path.
Корректность sync paths требует их guards/инициализации;
wrappers не приравниваются к аппаратному Cache Sync completion.

### Target controller initialization

`outer-controller-init.txt` устанавливает функцию
`a04a28f8..a04a298f`, полный CFG до return `a04a298c`:

1. Берёт `C=[a062db80]`, пишет 0 в `C+0x100`.
2. Вызывает `a04a1e7c`. Его полный body в `outer-init-candidates.txt`
   условно выдаёт `0xffff` в `C+0x77c`, **читает и ждёт нуля
   именно из `+0x77c`**, затем пишет 1 в `C+0x730`.
   Декомпилятор ошибочно назвал `ldr pc,[sp],#4` на выходе
   unrecovered jumptable; raw показывает обычный stack return.
3. Пишет `0x222` в `C+0x108/+0x10c`, меняет поля `C+0xf60`
   и `C+0x104` согласно сохранённым инструкциям,
   пишет `0x1ff` в `C+0x220`.
4. Повторно выдаёт `0xffff` в `C+0x77c`, ждёт чтением его нулевого
   значения, пишет 1 в `C+0x730`, затем 1 в `C+0x100`, возвращается.

Ранее описанный nonzero-control payload path имеет конкретный
target initializer с explicit by-way wait. Исполнение initializer,
фактические register values, controller Cache ID/revision и отсутствие
поздней перенастройки не наблюдались. Инициализатор не объявляется
безусловно выполненным.

### Первичный ARM документ: что получено и что нет

Найден первичный документ ARM **DDI0246H, CoreLink L2C-310,
Cache Maintenance Operations**, URL:
`https://support.arm.com/documentation/ddi0246/h/programmers-model/register-descriptions/cache-maintenance-operations`.
Поисковые excerpts с первичного домена сопоставляют
`0x730 = Cache Sync`, `0x7f0 = Clean and Invalidate Line by PA`.
Другой excerpt указывает, что соответствующие операции задерживают
slave ports до завершения. Это согласуется с target register layout
и **исключает обоснованность вывода “нет polling → нет completion”**.
Такого доказательства отсутствия completion здесь не делается.

Однако полный primary TRM body пока не получен:
PowerShell — TLS connection error; browser — navigation timeout;
официальный alternate developer URL — fetch error.
Проверка TLS не отключалась. Search excerpts не подменяют полный
документ и его условия/revision/errata. Точное применимое к target
silicon revision соответствие L2C-310 не доказано только offsets.
Дополнительный сторонний каталог ARM manual IDs не использован как
свидетельство completion.

Вывод условен: **если** target implements документированную L2C-310
семантику для этих операций и её условия выполнены, завершение может
обеспечиваться самой stalled MMIO operation, без software polling.
Полный contract выбранного controller/integration и DSP retention
по-прежнему не закрыты. Это точный остаток, не утверждение о дефекте.

Новые durable artifacts: `outer-init-refs.txt`, `outer-init-candidates.txt`,
`outer-target-init.txt`, `outer-controller-init.txt`, соответствующие
headless logs, `ExportOuterInitRefs.java`, `ExportOuterRange.java`,
`outer-control-candidates.txt`, `find_outer_constants.py`,
`outer-constant-candidates.json`, `fetch-arm-cache-document.ps1`,
`arm-cache-document-result.json`, `arm-cache-search-observations.json`.
Последний файл — явно обозначенная транскрипция tool results, не
полученный full TRM. Target instructions сохранены первичными
headless exports; четыре function requests первого candidate прохода,
четыре target-wrapper requests и два controller requests завершены.
Все изменения изолированной базы отброшены при read-only выходе.

**MEM-01 PARTIAL.** Даже условно завершённый cache maintenance не
задаёт правило времени жизни кадра или запрет DSP reuse до Remove.

## Повторный поиск полного PDF: отдельные маршруты (2026-12-19)

После публикации `8e9ef18` проверены не прежний HTML-fetch, а
следующие отдельные источники/маршруты:

* Поиск `"ddi0246h" pdf -site:support.arm.com` и
  `"DDI0246H" "documentation-service"` вернул только уже известный
  каталог cnblogs, без download URL нужного документа.
* Поиск `"L2C-310" "Technical Reference Manual" download` нашёл
  публичный AMD discussion с **другой** редакцией:
  `http://infocenter.arm.com/help/topic/com.arm.doc.ddi0246f/DDI0246F_l2c310_r3p2_trm.pdf`.
  Это ссылка на F/r3p2, не полученный H/r3p3; текст discussion
  не использован как замена первичному TRM.
* По аналогии проверен кандидат
  `https://infocenter.arm.com/help/topic/com.arm.doc.ddi0246h/DDI0246H_l2c310_r3p3_trm.pdf`;
  webfetch вернул `Unable to fetch`. URL — кандидат по naming pattern,
  его существование и содержание не установлены.
* `https://documentation-service.arm.com/documentation/ddi0246/h`:
  webfetch — `Unable to fetch`; независимый `curl.exe -I --max-time 25`
  завершился кодом 35, `Recv failure: Connection was reset`.
  Единственный показанный HTTP status `200 Connection established`
  относится к установлению proxy tunnel, не к ответу ARM origin.
* Публичный directory listing
  `https://www.haoyuelectronics.com/service/RK3066/reference/`
  успешно прочитан: только Cortex-A9 FPU, MPCore, NEON manuals и
  RK3066 schematics; L2C-310 TRM в этом listing нет.

Полный DDI0246H **не получен**. TLS-проверки не отключались;
логины, камера и целевая прошивка не использовались. Новых условий
Cache Sync completion из этих отрицательных результатов не следует.
Повторять те же запросы без нового источника нецелесообразно.
Остаются отдельные незакрытые части MEM-01: точная applicability
controller/revision/integration, сквозная visibility и DSP retention.
Авторский счёт остаётся 14/20, подтверждённый 9/20.

## Новый static PDF locator и ARM CMSIS reference (2026-12-19)

Метод изменён с общего web search на GitHub code search. Запрос
`"ddi0246" "documentation-service.arm.com"` нашёл один результат:
`SkiltonUSA/ZZDosBox-ARM-68K`, `docs/amiga-tinygl-rasterisation.md`,
commit `96b8ced7a14811dab5b801dca3b727652e55ed11`.
Он ссылается на конкретный новый locator:
`https://documentation-service.arm.com/static/5e8e1df188295d1e18d365bb`.
Это сторонняя подсказка к первичному URL, не подтверждение содержания PDF.

Проверки нового URL: webfetch `Unable to fetch`; Code Mode fetch —
`ECONNRESET`; browser — navigation timeout до document commit, пустая
вкладка закрыта автоматически. Заголовок PDF, его редакция и собственный
SHA-256 не получены. Поиск имени файла через GitHub
`filename:DDI0246H_l2c310_r3p3_trm.pdf` и `ddi0246 extension:pdf`
вернул по 0 результатов; это только предел code-search index.
Поиск static ID дал также сторонний файл
`Tkibbs14/gc3ds/docs/research/x2/2026-10-20-runs.json`, commit
`b75984c3126b09aeef1ea15a542501bd24ccc30b`, с заявленным manual hash
`7905475a394e1e4fc042423f321f6eaa30721566b1e831a539e719b8eea2aea6`.
Этот hash **не вычислен нами** и не заменяет проверку загруженного PDF.
Listing соседнего каталога содержит два JSON, не копию manual.

Вместо очередного повторения недоступного fetch получен отдельный
первичный ARM implementation reference, HTTP 200:
`https://raw.githubusercontent.com/ARM-software/CMSIS_5/5.9.0/CMSIS/Core_A/Include/core_ca.h`.
Версия зафиксирована тегом 5.9.0; это **не DDI0246H** и не доказательство
того, что прошивка собрана из CMSIS.

Дословный короткий excerpt, строки 1037–1042:

```c
/** \brief Cache Sync operation by writing CACHE_SYNC register.
*/
__STATIC_INLINE void L2C_Sync(void)
{
  L2C_310->CACHE_SYNC = 0x0;
}
```

Сопоставление с ранее сохранённым target:

| Операция | ARM CMSIS 5.9.0 | Target evidence | Предел |
|---|---|---|---|
| Sync | 1039–1042: одна запись **0**, без polling в helper | Запись **1** в `C+0x730` | Значения отличаются; их эквивалентность требует TRM |
| Invalidate by way | 1062–1075: mask для 8/16 ways, polling маски, затем Sync | `a04a28f8`: `0xffff→C+0x77c`, ожидание полного нуля, Sync | Похожий порядок, но не одинаковые guards/read mask |
| Clean+invalidate by PA | 1138–1142: PA command, затем Sync | Peek: PA batch в `C+0x7f0`, затем Sync | CMSIS не доказывает target batching/integration |

Это конкретный первичный пример ARM, в котором Sync helper не читает
completion, тогда как by-way helper явно poll-ит свой register.
Он дополнительно ограничивает прежний вывод об отсутствии polling:
сам по себе такой CFG не доказывает дефект. Однако implementation
reference не устанавливает аппаратную семантику write value 1,
completion scope, silicon revision или DSP retention.

**Результат:** новый точный PDF locator найден, полная редакция H пока
не проверена; новая ARM reference реализация сопоставлена без подмены
TRM. MEM-01 остаётся PARTIAL, авторски 14/20, подтверждено 9/20.

**Контрольная точка:** повторные PDF-fetch/search DDI0246H по перечисленным
маршрутам остановлены до появления нового конкретного источника. Locator
`5e8e1df188295d1e18d365bb` найден, но PDF не получен; его версия и hash
самостоятельно не проверены. CMSIS reference не заменяет TRM. Следующий
метод выбирается по отдельному критерию, без аппаратуры.
