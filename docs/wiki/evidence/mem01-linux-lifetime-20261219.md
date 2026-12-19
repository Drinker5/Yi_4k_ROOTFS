# MEM-01: Linux DSP-memory ioctl, статический срез

**PARTIAL.** Проверен один ранее не разобранный в перечисленных MEM-01
ledger Linux handler. Он возвращает тройку, а не осуществляет видимый
per-frame acquire/release. Это ограниченный контрпример гипотезе о
непосредственном frame-token guard в самом handler, не исключение guard в
callee или другом канале и не доказательство lifetime DSP payload. Продолжение
ниже исследует один непосредственный callee; его внешние вызовы остаются
границей.
Критерий [MEM-01](../../firmware-analysis-plan.md) не выполнен.
Авторский счёт 14/20, подтверждённый 9/20; hardware STOP сохранён.

## Выбор и непокрытые кандидаты

Прочитаны [inventory provenance](linux-inventory-provenance-20261219.md),
[completion](mem01-completion-20261219.md),
[cachemap](mem01-cachemap-20261219.md),
[producer](mem01-producer-candidates-20261219.md),
[descriptor provenance](mem01-descriptor-provenance-20261219.md) и
[consumer](mem01-descriptor-consumer-20261219.md). Они не содержат разбора
приведённых ниже конкретных материалов; это не утверждение о полном отсутствии
других документов.

1. **Выбран:** stock kernel `_part_lnx.a9s`, kallsyms
   `amba_dspmem_ioctl` `4027f77c`. Сходство с DSP-memory и наличие ioctl
   делают его кандидатом на независимый запрос; до экспорта название не
   доказывало frame protocol. Cachemap исследовал другой `amba_heap_mmap`.
2. `usr/bin/example_sharepreview`, 7664 bytes, SHA-256
   `fe543c5076f466e10abf935936616bec80be042ae320ce1dceb197a1e04d20b8`,
   [inventory CSV](linux-userspace-manifest-20261219.csv):78. Импортирует
   `mmap64` и `ambaipc_clnt_call`, но frame handler и его независимость от
   уже разобранного IPC не установлены; не выбран.
3. `usr/bin/example_framer`, 8644 bytes, SHA-256
   `860c88b0271b7fb79feba60cdc6319b4f69898c7f5e71eb7c67bc8fce9cdca84`,
   inventory CSV:78 (строка зависит от отображения заголовка; поиск по
   пути однозначен). Импортирует `AmbaNetFifo_PeekEntry` и
   `AmbaNetFifo_RemoveEnrty`; тело этого примера не исследовано, а сам
   NetFifo Remove уже рассмотрен в [ownership](shared-payload-ownership-20261219.md).
   Не считать его независимым DSP-протоколом; не выбран.

36 файлов `.ko` перечислены в [module inventory](linux-modules-20261219.md);
отдельного файла с именем iav там нет. Это не исключает встроенный или
иначе названный код. Data-only разбор 28519 stock kallsyms по шаблонам
`iav`, `ambarella_dsp`, `amba_dsp`, `query_frame`, `release_frame`,
`encode_frame` дал 21 совпадение включая `amba_dspmem_ioctl` и
`get_ambarella_iavmem_*`. Это не поиск всех возможных косвенных обработчиков.

## Идентичность и полный выбранный body

Source `/home/gleb/yi-build-stage2/base-parts/_part_lnx.a9s`: 5762864
байта, SHA-256 `d2a56ebe33f42866466b37b4a8ac29cf79a5c60c035ea776c431567ddeec1f7f`
проверен до и после. Stock, не readback камеры. Raw ARM LE; analysis mapping
`40008000..40586f2f`, file offset = VA − `40008000`; Ghidra metadata
imageBase `00000000`, не runtime base. Entry offset `0027777c`.
Ghidra exporter подтвердил тот же SHA, диапазон и imageBase. ELF candidates
fresh-tree hash также совпали с inventory.

`dspmem-ioctl.txt` содержит весь распознанный body
`4027f77c..4027f867`, decompile true и все инструкции, включая общий
return `4027f814` и обе ветви ошибок. `4027f794..7a0` допускает только
command `0x800c9901`; другие ведут к `-EINVAL`. При совпадении
`4027f7a8..7bc` вызывает `4002049c(1, &405a26d0, &405a26cc, &405a26c8)`.
При отрицательном результате — `-EINVAL`; иначе три output words
переносятся в stack buffer и при проверке user range копируются
`401f2600` как 12 байт. При отказе копирования — `-EFAULT`; обычный
успех — 0. Lock/unlock вызовы и все ветви в экспорте.

В этом body вход — command и user output pointer, нет входного frame
index/sequence и нет локального per-frame release/ack, сохранения
payload address/length по token или проверки reader completion перед reuse.
Три output words **не идентифицированы этим срезом как frame token либо
payload address/length**. Callee `4002049c` здесь не экспортирован: его
внутренние побочные эффекты и происхождение тройки остаются границей.
Поэтому исключена лишь прямая реализация такого token guard в показанном
body, не полная связь query с lifetime guard. Нет соответствия IDs/адресов
с конкретным RTOS/DSP frame, runtime и coherency не наблюдались.

## Артефакты и воспроизведение

`F:\TEMP\opencode\yi-preserved-20261219\mem01-linux-lifetime-20261219\`:
`kernel-candidates.txt`, `mem01-linux-candidates.py`,
`ExportReceiverEdges.java`, `dspmem-ioctl.txt`, `headless.log`,
`invocation.log`. SHA-256:

| файл | SHA-256 |
|---|---|
| kernel-candidates.txt | 5abc5783d4a8208ac1ccfd31c6bb42decf866df0ec44c1db0624241fc7784e74 |
| mem01-linux-candidates.py | fbc8248c7b3fdb29cd7f1359f531e875de28b57f3054841abe678a6c29d4c2fa |
| ExportReceiverEdges.java | a9ca4b17f8591a393bcabb36555cda2259d1ef15e365e2ed2b2112273985b63f |
| dspmem-ioctl.txt | 311132a213341cd933b0ead6b6e9eb1be24d76abb1393173c20fc8a6ce58a7e8 |
| headless.log | 67329f2ad9f9fb194b47e2046bb85c447e5d36a18fe664543588f42c6a8e53b |
| invocation.log | 9f3a7fd7b66c540a8feb503c6a2ea88aec19c1246689fb8f39e2ab9536edbf56 |

Скрипт кандидатов запускается WSL Python на сохранённом stock source,
без исполнения target. Для headless скопирован **изолированный**
`Z:\opencode\ipc01-kernel-20261219\Ipc01Kernel` в отдельный каталог
`Z:\opencode\mem01-linux-lifetime-20261219`; GUI база не изменялась.
Вызов, при наличии этой временной копии:

```powershell
$z='Z:\opencode\mem01-linux-lifetime-20261219'
$d='F:\TEMP\opencode\yi-preserved-20261219\mem01-linux-lifetime-20261219'
& 'E:\Soft\ghidra_12.2_PUBLIC\support\analyzeHeadless.bat' $z Ipc01Kernel -process _part_lnx.a9s -readOnly -noanalysis -scriptPath $z -postScript ExportReceiverEdges.java "$d\dspmem-ioctl.txt" 4027f77c -log "$d\headless.log"
```

Фактический запуск exit 0; logs подтверждают read-only и discard, строк
`SCRIPT ERROR`/`REPORT ERROR` не обнаружено. При повторе выбрать новые
выходные имена, чтобы не перезаписывать первичные evidence. Непосредственный
callee тогда не исследовался; его последующее продолжение приведено ниже.
До работы branch `feature/usb-webcam`, HEAD
`ccf3276c57bf6cbf06034a0fc65fe7bc592a092e`; tree содержал чужие изменения
`docs/usb-boot-choice.md`, `docs/usb-boot-link.md`, `opencode.jsonc` и
untracked `0`, два migration-result файла; они не изменялись. Устройства,
модули хоста, target ELF, эмуляция, commit и push не использовались.

## Продолжение: непосредственный callee `4002049c`

Для того же stock source SHA-256 до и после вновь равен
`d2a56ebe33f42866466b37b4a8ac29cf79a5c60c035ea776c431567ddeec1f7f`.
Новый единственный экспорт `callee-4002049c.txt` имеет тот же Ghidra SHA,
metadata imageBase 0 и mapping `40008000..40586f2f`. Он содержит полный
линейный распознанный body `4002049c..40020557` (entry file offset
`0001849c`), decompile true, возврат `40020554` (offset `00018554`).
В body нет switch, conditional branch или локального обхода: все его
инструкции включены. Внешние вызовы не раскрывались; их return values,
побочные эффекты, синхронизация и возможные изменения памяти неизвестны.

Raw факты и порядок:

1. `400204a0..ac` задаёт `r4=405875c0`, `r6=405875e0`. На входе
   `r0=1`, `r1=405a26d0`, `r2=405a26cc`, `r3=405a26c8` согласно
   сохранённому ранее handler. Указатели сохраняются в `r9/r8/r7`;
   input selector в `r10`. `400204c4` вызывает `4001d62c(405875e0)`,
   результат сохраняется в `r5`. Затем `4001c714(405875e0,0x20)` и
   `401f47a0(sp+0xc,0xc)`; их семантика здесь не присваивается.
2. `400204e8` читает слово по `405875c0` как указатель `P`, а
   `400204fc/504` читают слова `[P+0x104]` и `[P+0x100]`.
   `400204f4..510` формирует стековый 12-byte пакет
   `{6, input selector, результат 4001d62c}` и вызывает
   `402f3824(P, [P+0x100], [P+0x104], &packet, 0xc, 1)`.
   Нет проверки return этого вызова в показанном body.
3. Далее вызываются `40400754(40557c30)`, `4001d530(r5)` и
   `4001c42c(результат 4001d530,0x20)`. Их результаты и эффекты вне
   этой функции неизвестны. В частности, нельзя доказать, кем и когда
   заполнены три слова, или считать вызов успешным.
4. `40020534..54` (offset `00018534..00018554`) читает слова из RAM
   `405875e0`, `405875e4`, `405875e8` и последовательно записывает
   их через три output pointer, после чего безусловно возвращает 0.
   Эти RAM VA за пределом отображённых байтов source, поэтому не имеют
   здесь source file offset и не являются доказанными константами.

### Точное соответствие выходов ioctl

| Порядок в 12-byte output handler | Source word callee | Store callee VA / file offset | Destination handler |
|---|---|---|---|
| `+0` | `[405875e0]` | `4002053c / 0001853c` | `[405a26d0]` |
| `+4` | `[405875e4]` | `40020544 / 00018544` | `[405a26cc]` |
| `+8` | `[405875e8]` | `4002054c / 0001854c` | `[405a26c8]` |

Handler загружает эти destinations в таком же порядке в стек и передаёт
12 байт в `401f2600`; точка вызова callee `4027f7bc`, file offset
`002777bc`, сохранена в прежнем `dspmem-ioctl.txt`. Смысл слов как
base/size, адресов или token не следует только из этих инструкций.
На нормальном завершении **этого** callee он возвращает 0 без проверки
возвратов внешних функций; ветвь отрицательного return в handler не
вызывается этим показанным return, но abnormal поведение вызовов не оценено.

Для selector 1 показанный Linux route отправляет фиксированный opcode 6
и читает три глобальных слова; в двух показанных телах нет входного
per-frame token, локального refcount, sequence, release/ack или сравнения
reader completion с возможностью reuse. Это согласуется с запросом
общей metadata, а не доказывает его содержание или отсутствие
frame-specific операций внутри внешних вызовов. В частности, `r5` — только
неизвестный результат `4001d62c`, не доказанный frame token. Таким образом
**прямая локальная реализация frame-acquire/lifetime guard исключена в этих
двух body**, но полная классификация протокола и source трёх слов
упирается в нераскрытые внешние вызовы и изменяемую RAM. Не переносить
результат на RTOS/DSP. MEM-01 остаётся PARTIAL.

### Первичные данные продолжения

В том же durable-каталоге сохранены `callee-4002049c.txt`,
`callee-headless.log`, `callee-invocation.log` и `callee-manifest.txt`.
Использован прежний `ExportReceiverEdges.java` SHA-256
`a9ca4b17f8591a393bcabb36555cda2259d1ef15e365e2ed2b2112273985b63f`.
Команда из предыдущего раздела воспроизводима с новым output и адресом
`4002049c`, и отдельным log; точная команда в manifest. Exit 0; оба лога
подтверждают read-only и discard, `SCRIPT ERROR`/`REPORT ERROR` не найдены.

| файл | SHA-256 |
|---|---|
| `callee-4002049c.txt` | `b2dc56b5b09647b4eca9f2ebe5800cef4d86cae22daa46901053ec181ff01978` |
| `callee-headless.log` | `0f58b998eb62f4d248427541f7f1911826afb6fdbdce22a2f8112f6d955ed7b1` |
| `callee-invocation.log` | `6db02808b4d30b8b981ba0d53e6bf3cb389d6e69ae14ad50f96377235aed3fed` |

Исходник не менялся; handler повторно не экспортировался; ни один
транзитивный callee, target execution, устройство, commit или push не
использовались.
