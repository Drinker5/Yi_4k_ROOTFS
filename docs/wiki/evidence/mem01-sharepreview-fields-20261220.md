# MEM-01: SharePreview mapping и поля reader (2026-12-20)

## Результат и границы

**MEM-01 PARTIAL.** Новый полный экспорт helper уточняет локальную
арифметику отображений example, но не устанавливает runtime значения IPC,
семантику `k`, per-frame release, DSP retention или связь с конкретным
RTOS buffer. Формат ответа не объявляется DSP-контрактом. Авторски 14/20,
подтверждено 9/20; аппаратный STOP сохраняется. Это сохранение по
первичным артефактам, без повторного исследования firmware или аудита.

Предшествующий полный выбранный цикл и его условия — в
[example-lifetime evidence](mem01-linux-example-lifetime-20261220.md);
он повторно не экспортировался.

## Источник и адреса

По `manifest.txt:2–4`: stock ELF
`/home/gleb/yi-inv01-rfs-_0rekn84/tree/usr/bin/example_sharepreview`,
7664 байта, SHA-256
`fe543c5076f466e10abf935936616bec80be042ae320ce1dceb197a1e04d20b8`
до и после по сохранённым автором записям. ELF32 ARM LE EXEC, Ghidra
imageBase `00010000`; первый PT_LOAD: file offset `0`, VA `00010000`,
filesz `016c8`. Для выбранных инструкций и literals в этом сегменте
ELF file offset = analysis VA − `0x10000`; runtime load bias не наблюдался.
Source ELF при сохранении не пересчитывался.

## Шесть слов и helper

По `findings.md:8–26` и прежнему caller export, шесть 32-битных слов IPC
response обозначены `W0..W5` в `B+0x24..B+0x38`, где literal
`00010eec` / offset `00000eec` задаёт `B=000218a8`. Caller использует
успешный ответ длиной `0x18`; это позиции выходных слов, не доказанные типы.
Первый helper получает page-aligned offset `A1=W1 & ~0xfff` и вычисленную
длину из `W1/W2`, второй — `A2=W4 & ~0xfff` и длину из `W4/W5`;
точная арифметика длин, включая 32-bit wrap, сохранена в `findings.md:14–18`.

Новый `mapping-helper.txt:3–78` содержит полный распознанный
`FUN_000110d4`, body `000110d4..00011187`, entry offset `000010d4`,
return `00011184` / offset `00001184`, decompile true. Helper открывает
`/dev/mem`, вызывает `mmap64` с переданными offset и length и закрывает fd.
При ошибке open или `MAP_FAILED` возвращает 0; на успехе — результат
mapping. По прежнему caller export оба результата не проверяются.
`literals.txt:7–12` сохраняет значение flags `0x101002`, указатель и
байты строки `/dev/mem`; это не наблюдение работы устройства.

## Условная арифметика полей

Для helper results `M1/M2`, в обозначениях авторского `findings.md:28–48`:

* `D1=M1+W1-W0-A1`, `S=W0+D1`; `D2=M2+W4-W3-A2`, `R=W3+D2`.
  Старый цикл читает `k` из `S+4`, затем записывает его в `R+4`.
* **Только при** успешном mapping, стандартной линейной интерпретации
  физического offset `/dev/mem`, корректных диапазонах и отсутствии wrap
  соответствующие физические адреса полей — `W1+4` и `W4+4`.
  Численных PA нет: `W1/W4` — неизвестные runtime IPC outputs; успешный
  transport не доказывает корректность mapping или identity RTOS.
* При `k!=0` локальный путь использует
  `P=D1+*(u32 *)(S+0x28+4*k)` и
  `N=*(u32 *)(S+0x10+0x0c*(k-1))`, затем передаёт `P,N` в `fwrite`.
  Корректность индекса, границ, данных и результата `fwrite` не доказана.

`k` не классифицируется как ack, sequence или producer retention guard;
нет доказанной per-frame release-пары. Дальнейший IPC service и связь с
ранее описанным MEM-01 pool этим пакетом не исследованы.

## Артефакты и проверка

Durable-каталог:
`F:\TEMP\opencode\yi-preserved-20261219\mem01-sharepreview-fields-20261220`.
`manifest.txt:5–9` фиксирует отдельный скопированный проект
`Z:\opencode\mem01-sharepreview-fields-20261220\ExamplePreview`, полный
headless invocation с `-readOnly -noanalysis`, адресом `000110d4`,
а также команду `wsl --exec python3` для `literal_check.py`. Проект на
временном `Z:` — ограничение долговременной воспроизводимости.

Manifest сообщает exit 0. `console.log:38–42` и `headless.log:38–44`
показывают read-only обработку и запуск script; явной строки discard нет.
В обоих logs `SCRIPT ERROR`/`REPORT ERROR` не найдены; exit code в самих
этих строках не напечатан.

Восемь SHA-256 из `manifest.txt:11–18` пересчитаны и совпали:
`console.log`, `ExportReceiverEdges.java`, `headless.log`,
`literal_check.py`, `literals.txt`, `mapping-helper.txt`,
`source-after.txt`, `source-before.txt`. В частности,
`mapping-helper.txt` —
`9a8c03cb83e03a737dc6678534c01a1b1aed1478ab061855c36a5ae8f8ffa8e1`.
Прежний `preview-main.txt` пересчитан отдельно и совпал с manifest:
`c3a10293fe5093c42484397335092d310d4e50951cce6189a3d05cbc32f5f208`.
Одинаковые before/after файлы сообщают одинаковый source hash; это не
самостоятельный новый hash исходного ELF и не firmware-аудит.

## Следующий отдельный пакет

`yi-protocol` уже выполняет bounded сравнение точных IPC service/proc
constants из существующих exports с RTOS registration, максимум один
handler: установить применимость к MEM-01 либо различить другой preview
domain. Результат этого пакета здесь не предполагается.
