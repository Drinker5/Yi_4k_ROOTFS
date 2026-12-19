# MEM-01: SharePreview example и reader field, 2026-12-20

**PARTIAL.** Найден новый Linux example с локальным порядком чтения индекса,
записи reader field и передачи адреса в `fwrite`. Явной пары per-frame
acquire/release в выбранном body не найдено. Поэтому нельзя объявить запись
reader field блокировкой producer или доказанным lifetime кадра. MEM-01
остаётся PARTIAL, авторский счёт 14/20, подтверждённый 9/20. Аппаратный
STOP сохраняется.

## Сравнение материалов и выбор

Источник обоих файлов — сохранённое INV-01 fresh tree
`/home/gleb/yi-inv01-rfs-_0rekn84/tree/usr/bin/`; provenance и пределы —
[inventory](linux-inventory-provenance-20261219.md), строки имён и hashes —
[ELF CSV](linux-userspace-manifest-20261219.csv). Перед и после работы
фактические hashes совпали с inventory:

| ELF | Размер и SHA-256 | Imports и выбор |
|---|---|---|
| `example_framer` | 8644; `860c88b0271b7fb79feba60cdc6319b4f69898c7f5e71eb7c67bc8fce9cdca84` | `AmbaNetFifo_PeekEntry`, `AmbaNetFifo_RemoveEnrty`, Create и др.; строки `cbFrameReady`, `process_video_frame`. Это импорты и строки, а не доказательство конкретного call path данного примера. Не выбран: предположительный путь через те же API, что уже покрыты [MEM ownership](shared-payload-ownership-20261219.md), не показан независимым. |
| `example_sharepreview` | 7664; `fe543c5076f466e10abf935936616bec80be042ae320ce1dceb197a1e04d20b8` | `ambaipc_clnt_call`, `mmap64`, `fwrite`; строки `RT_SharePreview_GetMemInfo`, `active`, `reading`. Выбран как отличающийся локальный reader path; имена строк сами не доказывают семантики или lifetime. |

Оба `readelf`: ELF32, little-endian, ARM, EXEC. У `example_sharepreview`
нет импортов NetFifo Peek/Remove в сохранённой динамической таблице.
Это не исключает скрытые или косвенные вызовы. Предыдущий
[Linux lifetime ledger](mem01-linux-lifetime-20261219.md) не исследовал
эти example bodies; сопоставление не является повтором закрытого ioctl.

## Точный статический путь

Ghidra 12.2 imported изолированную копию `example_sharepreview`. ELF
imageBase `0x10000`; первый PT_LOAD имеет file offset `0`, VA `0x10000`,
filesz `0x16c8`. Поэтому для **указанных ниже инструкций** ELF file offset
= analysis VA − `0x10000`; это не runtime load bias и не правило для
остальных сегментов. Full recognized caller `FUN_00010a14`:
`00010a14..00010ee3`, entry offset `0xa14`, return `00010ee0` offset
`0xee0`; decompile true. Export показывает вызов `exit` на отдельной
ветви опций, остальные обнаруженные пути и обычный возврат. Отдельная
функция `FUN_000111a4` полностью `000111a4..00011243`,
entry offset `0x11a4`, decompile true. Никаких иных callees не
декомпилировали.

1. После успешного ответа вызова `ambaipc_clnt_call(...,1,...,0x18,...)`
   функция использует возвращённые слова для подготовки двух областей
   через `FUN_000110d4`; semantics и success этого helper здесь не
   проверены. Этот GetMemInfo-подобный запрос **сам по себе не является
   доказанным acquire кадра**. До цикла вызов `00010dac` передаёт `1`
   в `FUN_000111a4`; результат не проверяется.
2. При обозначении `S=piVar2[9]`, `R=piVar2[12]`,
   `D=piVar2[3]` (как в decompile) на каждой итерации
   `00010db8` читает `k=*(u32 *)(S+4)`, `00010dc0` пишет то же
   `k` в `*(u32 *)(R+4)`. Эти отдельные области и точный смысл `k`
   заданы только локальными обращениями. Если `k==0`, выводится строка
   об отсутствии валидных данных и путь идёт к sleep; при этом в `R+4`
   уже записан 0.
3. Если `k!=0`, `00010dd4..de8` вычисляет
   `P=*(u32 *)(S+0x28+4*k)+D`; `00010e14` вычисляет
   `E=S+0xc*(k-1)`, и `00010e6c` читает `N=*(u32 *)(E+0x10)`.
   При обычных валидных указателях `00010e80` вызывает
   `fwrite(P,1,N,stream)` после записи `k` в `R+4`, затем `fclose`.
   Другие видимые поля читаются для печати. Ни проверка bounds `k`,
   ни стабильность данных, ни успешность `fopen64/fwrite/fclose` в
   данном пути не доказаны; возвращаемые результаты здесь не проверяются.
4. В конце итерации `00010e98..ea4` вызывает sleep и уменьшает счётчик;
   loop выполняет 10 итераций при нормальном возврате вызовов. Следующая
   итерация перезаписывает `R+4` новым `k` (включая 0); отдельной
   обязательной записи 0 сразу после `fwrite` в показанном body нет.
   После последней итерации `00010eac` вызывает `FUN_000111a4(0)`;
   это session-level операция с параметром 0, а не показанная передача
   того же `k` как release token.

Immediate callee `FUN_000111a4` при наличии client вызывает
`ambaipc_clnt_call(client,2,&arg,4,&result,4,0xffffffff)`, возвращает
result при transport return 0, иначе `-1`; при отсутствии client сначала
вызывает непрослеженный helper. Это объясняет только формат двух
вызовов с 1 и 0, не доказывает delivery или реализацию сервиса.
Caller не проверяет результаты этих enable/disable вызовов. Ветви ошибок
startup/status/GetMemInfo и их возвраты сохранены в caller export;
явного per-frame cleanup при ошибках `fopen64`/`fwrite` в нём нет.
Сигнальный callback и внешние вызовы не исследовались.

**Граница вывода:** локально существует схема публикации `k` в `R+4`
перед доступом к данным; следующий index может заменить предыдущее значение.
Ни подтверждение reader field producer-стороной, ни гарантированное
удержание `P,N` до конца `fwrite`, ни соответствие конкретному MEM-01
encoded payload/RTOS/DSP не установлены. По разрешённому scope не найдено
доказанной пары frame-acquire/release; это не утверждение об отсутствии
других путей в обоих ELF или во всей прошивке.

## Артефакты и воспроизводимость

Первичные `preview-main.txt`, `preview-enable.txt`, `function-list.txt`,
`readelf`/`strings` обоих файлов, исходники scripts, логи и полный
manifest со всеми hashes и командами:
`F:\TEMP\opencode\yi-preserved-20261219\mem01-linux-example-lifetime-20261220\`.
Ghidra project — отдельный
`Z:\opencode\mem01-linux-example-lifetime-20261220\ExamplePreview`.
Вызовы read-only `-process -noanalysis` с адресами `00010a14` и
`000111a4`; import и два process завершились exit 0. Оба process log
говорят `Processing read-only project file`; явной строки `discard` нет,
поэтому она не заявляется. `SCRIPT ERROR`/`REPORT ERROR` не обнаружены.
`preview-main.txt` SHA-256
`c3a10293fe5093c42484397335092d310d4e50951cce6189a3d05cbc32f5f208`,
`preview-enable.txt` —
`b82698b486120a4cdc9587ca0551008491a46df0141af181fb6987721895d38c`.

На старте branch `feature/usb-webcam`, HEAD
`d7015aa542902c56371a187a3866d15de62a660a`; существовали чужие
изменения `docs/usb-boot-choice.md`, `docs/usb-boot-link.md`,
`opencode.jsonc`, untracked `0` и два migration-result файла; они не
изменялись. Исходные ELF не исполнялись, камера, SD, USB и сеть устройства
не использовались; commit/push не выполнялись.
