# MEM-01: threshold caller и descriptor enqueue (2026-12-19)

## Результат и границы

**MEM-01 PARTIAL.** В выбранном статическом пути проверка threshold
предшествует постановке трёхсловного descriptor в ring. Это не доказательство
DSP payload reuse/retention или завершения всех readers. Runtime выполнение
и достижимость входа не установлены; аппаратный STOP сохраняется.
Авторский счёт 14/20, подтверждённый 9/20.

Этот документ сохраняет авторский headless-пакет по его первичным файлам,
без повторного исследования и независимого firmware-аудита. Предшествующая
[транскрипция MCP](mem01-reuse-field-slice-20261219.md) отдельно описывает
threshold wrapper и её ограничение воспроизводимости.

## Источник и восстановленный switch

По `manifest.txt:1–5,23`, source — marked RTOS
`F:\TEMP\opencode\yi-preserved-20261219\yi-localbusy-v2-2749r-marked.a9s`,
SHA-256 `38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`;
автор повторно проверил неизменность hash. ARM LE32 v7, runtime
`a0100000..a0824f67`, source file offset = VA − `a0100000`;
metadata imageBase `0` — отдельно, не runtime base.

`switch-body.txt:1–42` показывает guard `unsigned(value-10)<=14`,
`ldrls pc,[pc,r3,lsl #2]` на `a04683d8` с A32 PC `a04683e0`.
15 таблицeчных слов:

| Index | Slot VA / file offset | Target |
|---|---|---|
| 0 | `a04683e0` / `003683e0` | `a0468b2c` |
| 1–6 | `a04683e4..a04683f8` / `003683e4..003683f8` | `a04683bc` |
| 7 | `a04683fc` / `003683fc` | `a0468710` |
| 8 | `a0468400` / `00368400` | `a0468c84` |
| 9 | `a0468404` / `00368404` | `a0468590` |
| 10 | `a0468408` / `00368408` | `a04684f0` |
| 11 | `a046840c` / `0036840c` | `a04683bc` |
| 12 | `a0468410` / `00368410` | `a04684a8` |
| 13 | `a0468414` / `00368414` | `a0468464` |
| 14 | `a0468418` / `00368418` | `a046841c` |

Экспорт сообщает девять различных targets, все `TARGET_IN_BODY true`,
`CONTAINS_CALL true` для `a0468f04` и `DECOMPILE_OK true`. Временный
Ghidra body имеет диапазоны `a04682f0..a04683df`,
`a046841c..a04693a3`, `a04693b0..a046ab2f`; таблица и промежуток
данных не включены как инструкции body. Скрипт явно добавлял computed
jump references по словам таблицы. Наличие targets в body и успешный
decompile не доказывают полноту всего CFG или семантики диспетчера.

`a04682f0` — кандидат entry с прологом, но входящий вызов в этой копии
не подтверждён; по manifest ограниченный aligned A32 raw BL scan не нашёл
совпадений, не исключая другие способы входа. Экспорт и manifest описывают
петли обратно в dispatcher, а не найденный function return; indirect BLX
и другие внешние вызовы остаются границами, их поведение не развёрнуто.
Исторический `body.txt` остановился на indirect jump и не содержал выбранный
call; его неполнота не относится автоматически к `switch-body.txt`.

## Выбранный путь и post callee

В `switch-body.txt:2067–2082`:

* `a0468f04` вызывает `a0466c38`; `a0468f08` сравнивает результат с −1,
  `a0468f10` при равенстве ветвится на `a0468f00`, где вызывается
  `a03bc320(100)` и выполняется повтор.
* При выходе из цикла подготавливаются поля структуры; `a0468f2c` загружает
  literal, `a0468f38` вызывает `a0468240`. `post.txt:1` фиксирует
  `a04693ac = a19c95d0`, offset literal `003693ac`; второй аргумент —
  указатель на подготовленную структуру.
* `post.txt:2–38,42–83`: `a0468240..a04682e7`, source offset `00368240`,
  берёт lock-подобный объект `param_1+0x10`, копирует три слова из
  `param_2` в текущую ring-позицию, сдвигает указатель на `0xc` и при
  превышении верхней границы устанавливает начало. При совпадении с другим
  указателем возвращает −1 после сообщения, иначе 0; затем освобождает
  объект. Интерпретация этих трёх слов и их последующее потребление не
  установлены этим пакетом.

Это порядок на выбранном статическом пути, а не доказательство назначения
всех очередей, фактического запуска или удержания DSP payload.

## Артефакты, инструменты и проверки

Durable-каталог:
`F:\TEMP\opencode\yi-preserved-20261219\mem01-threshold-caller-20261219`.
`manifest.txt` содержит историю предыдущих `scan.txt`, `scan-wide.txt`,
`body.txt`, `ThresholdScan.java`, `ThresholdScan2.java`,
`ThresholdBody.java` и их hashes. Финальный пакет:

| Файл | SHA-256 |
|---|---|
| `switch-body.txt` | `98ee62672ddb880cd777fefd6406abfb719f6e4bf057171391bad2953739a103` |
| `post.txt` | `b60c88ab923702ea7798f758670560a05f3aafbe64746e0efc3e6a3c3d3d9566` |
| `ThresholdSwitch.java` | `e97a4788f4ed325c65bc64ec1eb728716f8af6d0c8ca5425783f538ec4df22ab` |
| `ThresholdPost.java` | `6524e531552e194223374ea513e26639dfcf16b4b3215863e4335e9ea5113519` |
| `headless-switch.log` | `0f7cc883cf1ac81b2194838e136a9d5ff1bf7e69bd4f1c714cf8b0655b948d93` |
| `headless-post.log` | `dad0def9927bff7718bccdfa5e878957fbcde51d922725c458209df3dadb8665` |
| `invocation-switch.log` | `f150d91bd1945dfc749e7101fc1651d4e1f8fc55eda477b06579aecf76191135` |
| `invocation-post.log` | `7caee43006ad9f0a09d05cefa5a01211125565c454629d9b4b87dfa9c547a0c7` |

Эти восемь hashes пересчитаны при сохранении и совпали с manifest;
source hash здесь не пересчитывался. `invocation-switch.log:38–43` и
`invocation-post.log:38–43` фиксируют открытие изолированного проекта
`Z:\opencode\mem01-threshold-caller-20261219\DcfIsolated`, read-only
обработку, соответствующий script и output, затем discard изменений.
Manifest указывает `-noanalysis -readOnly` для всех запусков; полная
командная строка в просмотренных invocation logs не записана, поэтому
не представляется как самостоятельно восстановленная invocation.
Поиск `SCRIPT ERROR` по сохранённым `*.log` совпадений не дал; это не
заменяет независимый аудит. Временные references и disassembly отброшены.

## Следующий различающий шаг

Офлайн установить provenance и consumption трёх слов descriptor, прежде
чем отождествлять threshold с payload retention. Это направление, не
выполненный тест; повтор PDF-fetch не назначен, target execution запрещено.
