# DSP-02: новый публичный toolchain-кандидат

## Результат

**Пакет не допущен: нет различающего источника.**
Новый применимый первичный источник эффектов выбранной кодировки
`0x700203e7` не получен. DSP-02 остаётся OPEN;
счёт **14/20 авторски, 9/20 подтверждено**.

Этот проход проверял новый публичный repository-кандидат, не прежние
amboot text, GCC OR1K, vendor Learning или
[shipped object](dsp02-shipped-object-admission-20261220.md).
Не запускались Ghidra, сборки, firmware, эмуляция или устройства;
остановленные защитные ветви не затрагивались.

## Поиск и его технические ограничения

Обычный websearch по
`Ambarella ORC instruction set custom opcode DSP compiler architecture manual`
вернул **HTTP 403**. Доступная альтернатива SearXNG использована для:

1. `"Ambarella" "ORC" "instruction" -site:ambarella.com/developer`;
2. `Ambarella patent digital signal processor instruction set ORC opcode`.

Возвращённые результаты не содержали применимого первичного источника;
ответы также сообщали `too many requests` у Brave, CAPTCHA у DuckDuckGo
и отказ доступа у части других engines. Это **сбой/ограничение покрытия**,
не доказательство отсутствия публикаций или патентов.

Затем напрямую проверен новый ограниченный набор GitHub repository metadata:

| GitHub repository search query | HTTP | total_count | Кандидат |
|---|---:|---:|---|
| `ambarella toolchain` | 200 | 1 | `Chinhpham204719/AI-Cam-Neural-Integration` |
| `ambarella dsp` | 200 | 0 | Нет в результатах этого запроса |

Это поиск описаний репозиториев, **не полнотекстовый code search**
и не исчерпывающий поиск всех SDK.

## Проверенный новый источник

- [Репозиторий](https://github.com/Chinhpham204719/AI-Cam-Neural-Integration).
- Commit: `3a8d650f0954404138e0b3ef2077d743d88129e5`.
- Путь: `README.md`.
- Git blob: `e3d422f94e84d21ac4861fad33a29cd62554d5ea`.
- [Pinned README API](https://api.github.com/repos/Chinhpham204719/AI-Cam-Neural-Integration/readme?ref=3a8d650f0954404138e0b3ef2077d743d88129e5):
  HTTP 200.

Полный полученный README после base64 decoding:

```text
# AI-Cam-Neural-Integration
 Setting up a cross-compilation environment for the Ambarella CV25 chip. and build a neural network using the CV25 toolchain on the Ambarella chip-based MKVision camera.
```

Это заявление автора о **CV25 neural-network cross-compilation**, не
vendor-определение A9SE ORC encoding. README не содержит opcode mask/value,
operands, register/flags/memory/control effects выбранной инструкции.
Другие файлы repository не исследованы; их отсутствие или содержание
не предполагаются. Принадлежность автора производителю не установлена.

## Допуск по критерию DSP-02

- Недостающее: конкретная семантика либо различающее опровержение гипотезы.
- Новизна: новый идентифицированный repository README, не повтор прежних
  host-loader и generic compiler descriptions.
- Применимость: связь CV25 neural toolchain с точной выбранной A9SE
  DSP-кодировкой **не установлена**.
- Два семантически различимых исхода и target mapping: не заданы источником.
- Решение: новый Ghidra-пакет не назначать; не расширять произвольное
  дерево файлов на основании слова toolchain.

Применимый первичный ISA/intrinsic/RTL источник остаётся необходимым
входом, а не найденным результатом. Не утверждается исчерпание
публичных или всех безопасных методов.

## Воспроизводимость и граница свидетельств

GitHub API endpoints использованы read-only:

```text
GET /search/repositories?q=ambarella%20toolchain&per_page=5
GET /search/repositories?q=ambarella%20dsp&per_page=5
GET /repos/Chinhpham204719/AI-Cam-Neural-Integration/commits?per_page=1
GET /repos/Chinhpham204719/AI-Cam-Neural-Integration/readme?ref=3a8d650f0954404138e0b3ef2077d743d88129e5
```

Таблица и README выше — транскрипция фактических tool responses, не
заявленный сохранённый raw HTTP export. Поисковые результаты изменяемы;
прочитанный README идентифицирован commit/blob. Бинарный образ не получен,
SHA-256 и runtime mapping этому тексту не приписываются.

## Уточнение: vendor compiler/opcode repository metadata

Дополнительно выполнены три новых GitHub repository metadata запроса
через тот же `/search/repositories`, `per_page=5`:

| query | HTTP | total_count |
|---|---:|---:|
| `ambarella gcc` | 200 | 0 |
| `ambarella binutils` | 200 | 0 |
| `ambarella or1k` | 200 | 0 |

Нового первичного ISA/intrinsic/RTL-источника эти запросы не дали.
Они не проверяют содержимое всех репозиториев и не доказывают отсутствие
vendor forks. Допуск аналитического пакета не выполнен, DSP-02 OPEN.
Продолжение такими же вариациями repository metadata запросов без новой
зацепки не назначается: это не различающий семантический метод.

Организационный блокер остаётся отдельным: действующий порядок откладывает
итоговую проверку до завершения 18 аналитических строк, среди которых есть
остановленные ветви. Изменить эту очерёдность может только владелец;
проведение аудита текущих результатов не закрывает их пробелы автоматически.

## Один прямой запрос Google Patents — 20.12.2026

Транскрипция переданного read-only результата `yi-evidence`, не сохранённый
raw HTTP log. Главная [Google Patents](https://patents.google.com/) ответила
HTTP 200, title `Google Patents`. Введён один запрос:
`assignee:Ambarella ("instruction encoding" OR "instruction set" OR operand)`.

Фактический URL выдачи:
`https://patents.google.com/?q=assignee:Ambarella+(%22instruction+encoding%22+OR+%22instruction+set%22+OR+operand)&oq=assignee:Ambarella+(%22instruction+encoding%22+OR+%22instruction+set%22+OR+operand)`.
Результаты загрузились визуально; HTTP-статус самой выдачи инструмент не сообщил.
Примеры заголовков на первой показанной странице:

- Optimize the audio capture during conference call in cars
- Fixed pattern calibration for multi-view stitching
- Unsupervised multi-scale disparity/optical flow fusion

По названиям применимый кандидат не обнаружен; патентные документы не
открывались, следующие страницы не проверялись. Об отсутствии инструкционных
сведений в содержимом патентов выводов нет. Новизна — прямой публичный каталог
вместо SearX, не семантическое свидетельство.
**НЕЯСНО / новый DSP-пакет не допущен**; исчерпание поиска не заявляется.
Счёт не изменился: 16 DONE, 3 PARTIAL, 1 OPEN.

## SearXNG googlecse: выполненные запросы

Транскрипция отчётов поискового агента, не raw export: `instance_info` показал enabled `googlecse`, engine выбран явно.
| Запрос | Результат |
|---|---|
| `site:ambarella.com Ambarella` | Контроль: 5 vendor pages (main/developer/history/executive team/products), не открывались |
| `"Ambarella" "cust1"` | 0 результатов |
| `"700203e7" "instruction"` | 0 результатов |
| `"Ambarella" "ORC" "compiler"` | 5: cbuild-ng — ранее изученный дубль GStreamer ORC; 2 wordlists, HN jobs и AWS SageMaker ORC storage неприменимы; новые документы не открывались |
| `Ambarella ORC assembler opcode -GStreamer -CVflow -site:huggingface.co -site:cl.cam.ac.uk` | 0 результатов |

Во всех ответах `unresponsive_engines: []`; upstream HTTP status инструмент не сообщил. Нулевые выдачи не доказывают отсутствие, контроль не доказывает полноту. Первичный источник не получен; operands/effects `0x700203e7`/`0x7c0203e7` не установлены. DSP-02 OPEN; 16 DONE, 3 PARTIAL, 1 OPEN без изменений.

Позднее [OR1200 RTL проверен](dsp02-or1200-rtl-20261220.md), но неприменим к target без доказанной связи.
