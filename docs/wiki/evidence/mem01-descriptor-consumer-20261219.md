# MEM-01: consumer metadata descriptor (2026-12-19)

## Результат и границы

**MEM-01 PARTIAL.** Найден конкретный статический consumer трёхсловной
metadata-записи; выбранное продолжение пока не устанавливает payload reuse
guard, DSP destination или retention. Копирование descriptor не является
доказательством копирования payload. Достижимость в runtime не наблюдалась.
Авторский счёт 14/20, подтверждённый 9/20; аппаратный STOP сохраняется.
Это сохранение авторского пакета по первичным файлам, без повторного анализа
или независимого firmware-аудита.

Предшествующие результаты: [provenance](mem01-descriptor-provenance-20261219.md)
и [threshold caller](mem01-threshold-caller-20261219.md).

## Идентичность и метод поиска

По `manifest.txt:1–4` source — marked RTOS
`F:\TEMP\opencode\yi-preserved-20261219\yi-localbusy-v2-2749r-marked.a9s`;
SHA-256 `38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`
автором проверен до и после. Raw ARM LE32 v7, runtime
`a0100000..a0824f67`, file offset = VA − `a0100000`; metadata imageBase
`0` отдельно. Source hash при сохранении не пересчитывался.

`scan.txt:1–8` перечисляет шесть aligned literals `a19c95d0`:
`a04658f4`, `a046667c`, `a0466ae4`, `a0466d10`, `a04693ac`,
`a046ab30`, с offsets соответственно `003658f4`, `0036667c`,
`00366ae4`, `00366d10`, `003693ac`, `0036ab30`.
В рамках шаблона scan нет выведенных MOVW/MOVT-пар для `a19c95d0`
или `a19c9be4`: тот же регистр, расстояние до восьми instruction slots.
Это не доказательство отсутствия иных materializations.

Дополнительный `cell-scan.txt:65–81` нашёл кандидаты обращений к offsets
`0x414/418/41c/420`, включая `a046ab60..a046aba0`. Scan рассматривает
aligned A32 raw words, без Thumb и проверки base/register или того, что
кандидат — код. `literal-refs.txt` содержит bounded PC-relative LDR scan
только `a0464800..a046bbfc`. `call-scan.txt:1–3` находит raw A32 BL
к `a046ab38` в `a046305c` / offset `0036305c`, также без общего
утверждения об отсутствии других способов вызова.

## Полный consumer body

`consumer-body-final.txt:1–30,59–120` экспортирует
`FUN_a046ab38`, body `a046ab38..a046abaf`, offset entry `0036ab38`,
`DECOMPILE_OK true`. Исторический `consumer-body.txt` с entry `a046ab44`
устарел: manifest отмечает ошибочный выбор entry до пролога.

В пределах этого body `a046ab4c` вызывает `a03bc46c` для `param_1+0x10`,
затем `a046ab60..a046ab7c` читает три слова через указатель
`context+0xb418` и записывает их в output. `a046ab88..a046aba0`
продвигает read pointer на `0xc`, при unsigned превышении
`context+0xb420` устанавливает `context+0xb41c`; далее вызывается
`a03bc498` и возвращается 0. В этом body проверки empty нет. Это не
вердикт о дефекте: guards caller и runtime состояние отдельно не доказаны.

## Выбранный caller и downstream

`dispatch-scan.txt:81–148` — экспорт диапазона, а не утверждение о полном
разборе всего dispatcher. При показанных guards `a046305c` вызывает
`a046ab38` с `r0=0xa19c95d0`, `r1=sp+4`. Далее выбранная ветвь читает
byte `[sp+4]` и word `[sp+0xc]` выходной 12-byte записи, переносит их
соответственно в `sp+0x20` и `sp+0x10` новой структуры; затем
`a04630c0` вызывает `a0452254`. Для descriptor из предыдущего выбранного
пути этот byte имеет значение 5. Halfwords предыдущего descriptor не
перенесены в **эту** структуру на показанном пути; это не утверждение
об их использовании во всех иных путях. Значение 5 не отождествляется
с известным смыслом команды.

`next.txt:1–2,240–286,374–422,617–635` содержит экспорт
`FUN_a0452254` и показывает условное копирование новой структуры из
восьми слов в область, а затем вызов `a03bc598` либо `a044e8d4` в
соответствующих ветвях. Их тела этим пакетом не исследованы; успешный
decompile не доказывает runtime-доставку или payload ownership.

## Артефакты и проверки

Durable-каталог:
`F:\TEMP\opencode\yi-preserved-20261219\mem01-descriptor-consumer-20261219`.
`manifest.txt:5–18` сохраняет точные PowerShell invocations трёх scan
scripts и пяти headless scripts с `-noanalysis -readOnly` в отдельном
`Z:\opencode\mem01-descriptor-consumer-20261219\DcfIsolated`.
Временный проект на `Z:` — ограничение долговременной воспроизводимости.
`candidate-scan.txt`, `literal-refs.txt`, `dispatch-scan.txt` — bounded
экспорты; не заменять их полным CFG.

Все 13 перечисленных в `manifest.txt:20–32` SHA-256 пересчитаны и совпали:
семь exports `scan.txt`, `cell-scan.txt`, `call-scan.txt`,
`literal-refs.txt`, `consumer-body-final.txt`, `dispatch-scan.txt`,
`next.txt`, три Python scan scripts и `DescriptorConsumerBody.java`,
`DescriptorDispatch.java`, `DescriptorNext.java`. Полные hashes находятся
в manifest; hash-проверка не является firmware-аудитом.
В сохранённых headless/invocation logs `SCRIPT ERROR` и `REPORT ERROR`
не найдены; все invocation logs сообщают read-only. Final consumer и
next invocation logs явно сообщают discard; отсутствие строки discard в
candidate/dispatch logs не заменяется утверждением о её наличии.

## Решение о продолжении

Решение координатора: пока не продолжать `a03bc598` / `a044e8d4`.
Следующий пакет направлен на оставшиеся исходные context materializations
`a0460f28` / `a04610c4`; результата этого пакета здесь нет.
