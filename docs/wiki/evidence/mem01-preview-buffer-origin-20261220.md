# MEM-01: происхождение SharePreview buffers (2026-12-20)

## Результат и границы

**MEM-01 PARTIAL.** Авторский bounded срез нашёл initializer двух
SharePreview regions и условное происхождение слов ответа proc 1.
Применимость этих regions к NetFifo/VideoEnc payload и retention не
установлена. Различие allocation calls и ролей объектов не доказывает
ни несовпадения, ни совпадения runtime адресов. Авторски 14/20,
подтверждено 9/20; аппаратный STOP сохраняется.

Это сохранение по первичным экспортам без повторного исследования firmware
и независимого аудита. Предшествующие свидетельства:
[registration и handler](mem01-preview-registration-20261220.md),
[исправленный endpoint ID](mem01-preview-id-contract-20261220.md),
[Linux mapping fields](mem01-sharepreview-fields-20261220.md).
Совпадение статических endpoint constants не доказывает доставку или
идентичность буферов.

## Source и условия initializer

По `manifest.txt:1–7` source — marked RTOS
`F:\TEMP\opencode\yi-preserved-20261219\yi-localbusy-v2-2749r-marked.a9s`;
SHA-256 `38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`
проверен автором до и после. Raw ARM LE32 v7; runtime mapping
`a0100000..a0824f67`, file offset = VA − `a0100000`; metadata imageBase
`0` отдельно. Source hash при сохранении не пересчитывался.

`writer-full.txt:1–2,36–173` содержит полный распознанный
`FUN_a0248530`, body `a0248530..a02489db`, entry offset `00148530`,
decompile true; обычные return-инструкции `a02486c8` и `a0248754`.
Для выбранной ветви новых allocations active flag `[a1443d18]` равен 0,
входной `C` ненулевой, `a0238160()` возвращает не 0, `*[C+0]` ненулевое,
а `X=*(u16 *)(C+0x14)` и `Y=*(u16 *)(C+0x16)` ненулевые.
Пусть `T=X*Y`, `N=0x38+3*T`. Поля `C+0x10/+0x12` также сохраняются,
но их высокоуровневый смысл здесь не установлен.

## Выбранная success-ветвь и response

`writer-full.txt:193–279` сохраняет первичные инструкции с VA, raw bytes и
offsets; ключевые точки:

| VA / file offset | Bytes | Факт на выбранной ветви |
|---|---|---|
| `a0248570 / 00148570` | `007095e5` | чтение pool input `*[C+0]` |
| `a0248594 / 00148594` | `99060be0` | вычисление `T=X*Y` |
| `a0248598 / 00148598` | `087084e5` | сохранение pool input в `[a1443d20]` |
| `a02485cc / 001485cc` | `386086e2` | добавление `0x38` к `3*T` |
| `a02485d8 / 001485d8` | `7e4801eb` | вызов `a029a7d8` для первого region, с alignment `0x20` |
| `a02485f4 / 001485f4` | `fcc10afa` | вызов `a04f8dec(base1,0,N)` после успешного allocation |
| `a024860c / 0014860c` | `006080e5` | `[a1443d3c]=N` |
| `a0248628 / 00148628` | `00e088e5` | `[a1443d44]=base1` |
| `a024863c..a0248644` / `0014863c..00148644` | `30b08ee5`, `34708ee5`, `2cc08ee5` | три указателя в первом объекте |
| `a0248650 / 00148650` | `604801eb` | второй `a029a7d8`, size `8`, alignment `0x20` |
| `a024866c / 0014866c` | `00c081e5` | `[a1443d48]=8` |
| `a02486b0 / 001486b0` | `00c082e5` | `[a1443d38]=base2` |
| `a02486b4 / 001486b4` | `e6fdffeb` | вызов registration `a0247e54` |
| `a02486c0 / 001486c0` | `0030c4e5` | запись active flag 1 |

Первый allocation получает `*[C+0]`, выходные `base1`/`handle1`,
запрошенный размер `N` и alignment `0x20`. После успеха вызывается
обнуление `N` байт; в header записываются `handle1` в `+0` и 0 в `+4`.
Три указателя в `+0x2c/+0x30/+0x34` равны соответственно
`base1+0x38`, `base1+0x38+T`, `base1+0x38+2*T`. Это локальная раскладка
запрошенного объекта, не доказанный фактический runtime интервал.

Второй allocation использует сохранённый pool input, выходные
`base2`/`handle2`, размер 8 и alignment `0x20`. На success-path восемь
байт отдельно обнуляются, затем в `base2+0` пишется `handle2`, в `+4` — 0.
При ошибке второго allocation показана очистка через `a03bc714(*base1)`
и обнуление глобального `base1`; семантика нижнего cleanup не расширена.
Если active flag уже ненулевой, отдельный путь обнуляет `+4` существующих
обоих объектов, вызывает `a04987f0` с размерами `0x38` и `8` и возвращает
0, не повторяя allocations.

По уже сохранённому `handler.txt` proc 1 при ненулевом active flag и
сохранности этих globals условно выдаёт `W0=base1`,
`W1=a04a3b24(W0)`, `W2=N`, `W3=base2`,
`W4=a04a3b24(W3)`, `W5=8`. При нулевом flag response — 24 нулевых
байта. Применимость требует соответствующей регистрации и доставки,
успешной инициализации и сохранности globals; helper translation сам по
себе не доказывает активное MMU или физический alias.

## Сопоставление и остановка

По авторскому `findings.txt:9` ранее сохранённый VideoEnc ring использует
другие globals/config и context `+0x54/+0x50`. Отдельные вызовы allocation
и роли preview objects не доказывают disjoint addresses или identity:
pool input `C+0`, результаты allocator, время жизни и последующие изменения
неизвестны. Preview не приравнивается к NetFifo retention.

Решение координатора: сохранить bounded preview result, не выдавая его за
выполнение критерия MEM-01. Этот срез остановлен на runtime allocator inputs
и outputs; initializer повторно не исследовать, дальнейшую цепочку или
allocator здесь не раскрывать.

## Артефакты и воспроизводимость

Каталог:
`F:\TEMP\opencode\yi-preserved-20261219\mem01-preview-buffer-origin-20261220`.
`manifest.txt:8–16` содержит полный PowerShell invocation scan и двух
headless scripts `PreviewWriterWindow.java` / `PreviewWriterFull.java`,
с `-noanalysis -readOnly` в отдельном скопированном проекте
`Z:\opencode\mem01-preview-buffer-origin-20261220\DcfIsolated`.
Его временный путь — ограничение долговременной воспроизводимости.
Scan ограничен aligned A32 MOVW/MOVT patterns без reaching-def/Thumb
validation и не доказывает отсутствие косвенных writers.

Все 10 SHA-256 из `manifest.txt:18–27` пересчитаны и совпали;
`writer-full.txt` —
`5e6c3585edc4ea9c674a37bc456646bff4baa83c0292bf1f0d3475ef65e85afb`.
Прежний `handler.txt` отдельно пересчитан и совпал с manifest —
`94f0644df9c314df51eebcb758f7f3bccabcdb6a840a04fffbb529facdfa4743`.
Оба invocation logs показывают read-only; `writer-invocation.log:43`
явно показывает discard, в window invocation такой строки нет.
`SCRIPT ERROR`/`REPORT ERROR` в сохранённых logs не найдены.
Проверка hashes не является firmware-аудитом.
