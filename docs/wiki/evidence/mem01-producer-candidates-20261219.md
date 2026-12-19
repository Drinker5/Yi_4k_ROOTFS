# MEM-01: два producer context candidates (2026-12-19)

## Результат и границы

**PARTIAL.** Первый candidate оказался уже сохранённым initializer,
второй — новым bounded body, условно сбрасывающим `+0x3c` и вызывающим
две операции с callback. Ни один результат сам по себе не устанавливает
payload reuse guard или удержание всех readers. Это сохранение авторского
пакета по первичным экспортам, без повторного исследования и независимого
firmware-аудита. Runtime не наблюдался; аппаратный STOP сохраняется.
Счёт: 9 DONE, 5 COMPLETE_PENDING, 3 PARTIAL, 3 OPEN; авторски 14/20,
подтверждено 9/20.

## Идентичность

По `manifest.txt:1–4` source — marked RTOS
`F:\TEMP\opencode\yi-preserved-20261219\yi-localbusy-v2-2749r-marked.a9s`;
SHA-256 `38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`
автором проверен до и после. Raw ARM LE32 v7; runtime
`a0100000..a0824f67`, file offset = VA − `a0100000`, metadata imageBase
`0` отдельно. Source hash при сохранении не пересчитывался.

## Первый candidate: повторное использование прежнего evidence

`a0460f28/a0460f30` входят в ранее полностью сохранённую
`a0460ec4..a04610b7`, entry offset `00360ec4`:
`F:\TEMP\opencode\yi-preserved-20261219\mem01-completion-20261219\rtos-export-v2.txt:2–214`.
На условной ветви инициализации `a0460f74/a0460f78` обнуляют пары
слов `+0x40/+0x44` и `+0x48/+0x4c`; `a0460f7c..a0460f88` записывают
в `+0x54/+0x50` первые два слова аргумента. Это сохранённый context init,
а не новый экспорт или новое продвижение. Глобальный runtime и назначение
всех callers не следуют из этого совпадения.

## Второй candidate: bounded deactivation body

`candidate.txt:19–76` содержит `FUN_a04610b8`,
`a04610b8..a046113f`, entry offset `003610b8`;
`CONTAINS_10c4 true`, `DECOMPILE_OK true`. Пара materialization
`a04610c4/a04610cc` задаёт `a19c7a00`; индекс выбирает один из двух
context с шагом `0x80`. Первая инструкция entry предшествует stack prologue;
полнота incoming xrefs не заявляется.

В пределах показанного body:

* `a04610e8` вызывает `a03bc46c` с context `+0x08`, затем
  `a04610ec..a04610f4` читает halfword context `+0x3c` и сравнивает с 1.
* При равенстве `a0461120` обнуляет это поле и вызывает `a02c1298`
  дважды, с `4` и `5` и callback `a0460754`; затем переходит к общему
  освобождению через `a03bc498` и возврату 0.
* Иначе вызывается `a02a70ec`, затем тот же unlock и возврат 0.

В этом body нет прямого обращения к consumed `+0x48/+0x4c`, ring
`+0x50/+0x54`, aggregate reader или payload guard. Семантика вызываемых
функций и callback этим срезом не расширена: отсутствие прямой операции
здесь не исключает её в других телах или косвенных путях.

## Артефакты и воспроизводимость

Каталог `F:\TEMP\opencode\yi-preserved-20261219\mem01-producer-candidates-20261219`.
Manifest сохраняет invocation:

```powershell
$d='F:\TEMP\opencode\yi-preserved-20261219\mem01-producer-candidates-20261219'
$p='Z:\opencode\mem01-producer-candidates-20261219'
& 'E:\Soft\ghidra_12.2_PUBLIC\support\analyzeHeadless.bat' $p DcfIsolated -process 'yi-localbusy-v2-2749r-marked.a9s' -noanalysis -scriptPath $d -postScript ProducerCandidate.java "$d\candidate.txt" -readOnly -log "$d\headless.log" *> "$d\invocation.log"
```

Проект скопирован из исторического изолированного `DcfIsolated`, не общей
CodeBrowser-базы; временный `Z:` — предел долговременного воспроизведения.
Manifest сообщает exit 0; `invocation.log:38–43` подтверждает read-only,
script и discard, но не печатает exit code. В двух logs `SCRIPT ERROR` /
`REPORT ERROR` не найдены.

| Файл | SHA-256 |
|---|---|
| `candidate.txt` | `35a4008e95cc9ba58669638a3cf7e3092716b0193306d5d0a45a0da24ed92867` |
| `ProducerCandidate.java` | `16aff6eedba68102b4368f6da8a771a2fb6a3a4a46e5688b2278fae9069608b5` |
| `headless.log` | `6587203d44225a330b497c3eeea5bf579398ddde52c664ef97ed6d67f4decf5b` |
| `invocation.log` | `fd3bb99f8fbddab6009acf96868850216ab05565d40ba8dc5403e741c89363a6` |
| прежний `rtos-export-v2.txt` | `49ef4db4fedc128bc7f35322b4041a788796db6646b46b4c499566245cb2e104` |

Все пять hashes пересчитаны при сохранении и совпали с manifest;
это проверка артефактов, не аудит firmware.
