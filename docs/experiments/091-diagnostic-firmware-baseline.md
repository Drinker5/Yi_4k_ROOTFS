# 091. Ограниченная диагностическая прошивка 2750d

Цель этапа разработки — собрать проверяемую диагностическую прошивку для
локализации отказа видео, а не объявить причину устранённой. Ниже переданные
проверенные результаты и открытые задачи на базе HEAD `3069549`. Поручение
собрать первый ограниченный диагностический кандидат выполнено; более широкая
цель локализации и покрытия не достигнута. Независимый verifier завершил
**PASS офлайн-сборки в ограниченных границах**, замечаний нет; наблюдений
камеры и аппаратного допуска нет.

**Новое решение владельца:** факт сборки `2750d` не означает готовность
нужной диагностической firmware. Два события-попытки не установят причину;
это исследовательский прототип, установка не планируется. Единственный
feasibility gate завершён **FAIL / STOP**: обязательные контракты не доказаны.
Полезный модуль не связан, размер не измерен и исполняемое покрытие не
проверено; это не измеренное невмещение. Нужен отчёт владельцу и его решение
об архитектуре или ограничениях; никаких дальнейших исследований, устройства
или новых limited builds по умолчанию. Отсутствие доказательства
ownership не означает отсутствия памяти. Изолированные модели не являются
наблюдениями камеры, старые независимые ревью не распространяются на поздние
авторские исправления. [Актуальный план](../webcam-next.md#актуальное-решение-владельца-полезный-сквозной-срез).

## Единственный gate: конкретные пробелы

[Отчёт](../../experiments/usb-mode/results/video-full-gate-20261219.md) и
[audit](../../experiments/usb-mode/audit_video_full_gate.py): фактический
exit 2, baseline `523634af…` воспроизведён с 52 hooks без пересечения
reservations; owned code 264, state 256, другие хвосты `[4,4,8,8,0]`.
MMU-доказательство state относится только к модели. Машинный JSON на Z:
временный и не является единственным свидетельством.

Не доказаны: return и корреляция фактического start — `0xa02333ac →
0xa01e6598` ставит событие и не подтверждает успешный старт; exact post-return
ABI и семантика результата USB submit `0xa04c9488`; привязка descriptor —
в 091 указана длина `+0x18`, старый harness моделирует pointer `+0x18` и
длину `+0x1c`. Это могут быть разные структуры, их соответствие не доказано.
Размер linked useful module — **NOT BUILT**, executable coverage PASS —
**NOT CLAIMED**. Не считать отказ доказательством недостатка места.

## Собранный контейнер

Комплект сохранён в
`F:\TEMP\opencode\yi-preserved-20261219\limited-diagnostic-2750d-93ae223a66124f5a9a9d50d01c3760e1\`.
Файл `LIMITED-DIAGNOSTIC-2750d.experimental.bin` — 59 188 220 байт, SHA-256
`bd9482d932ab31b81ba2253c8919c64c1eb5e6257676f3e64137c3caaf65b5b1`.
Build exit 0, по переданному результату проверка финальной копии exit 0.
Manifest `limited-diagnostic-build-manifest.json`, точный builder argv и
журналы — в `packaging\manifest.json` и рядом. Контейнер, raw, повторно
извлечённый RTOS и source manifest проверены по хешам; parent roundtrip
побайтно совпал, извлечённый raw совпал с исходным, остальные восемь секций
не изменились, проверки CRC и структуры прошли. Marker `2750d`; 228 из 264
байт кода, 191 изменённый байт в 38 диапазонах raw относительно 2749r.

По переданному независимому результату повторная распаковка подтвердила
размер и хеш контейнера, raw `da357142…`, побайтное совпадение восьми
остальных секций с parent и `inspect` CRC секций, cumulative и final — PASS.
Extractor выдал `Detection finished with unusual condition, verify files`
и для parent, и для candidate; предупреждение сохраняется, CRC проверены
отдельно. Независимо подтверждены 191 байт и 38 spans в точном whitelist
manifest, код 228/264, отсутствие изменений local-busy и cold state
`gate=0`, `incomplete=1`.

Итоговый manifest называет артефакт **LIMITED DIAGNOSTIC BUILD**, тогда как
универсальный packaging manifest указывает **FUNCTIONAL INTEGRATION NOT
VERIFIED**. Это совместимые утверждения: собран ограниченный кандидат,
функциональная интеграция и поведение на камере не доказаны.

## Ограниченный raw 2750d: только попытки

Первый ограниченный диагностический build выбран с учётом доказанного owned
budget 288 байт; широкое покрытие причинной цепочки не выполнено. По
переданному результату воспроизведена базовая цепочка, затем создан raw
`yi-diag-attempt-2750d.a9s` в указанном комплекте с SHA-256
`da3571420928e4e8e5cc2cc3a29b6ab6978fb7c262783146f5701a769e9d294b`;
manifest `yi-diag-attempt-2750d.json` там же имеет SHA-256
`22371215855bcbd851695b4f8dc3411d261c263dd56226329b4060e1f8db35df`.
Ранее рабочие копии находились на временном RAM-диске Z:. В manifest: 228 байт кода в 264-байтовом диапазоне,
marker `2750d`, whitelist различий и explicit `incomplete=1`.

[Генератор](../../experiments/usb-mode/video_diag_attempt_candidate.py)
имеет SHA-256 `2fe34dd549e301ae3d275af6d4f272eedf42d9232f519964236d25eabb02bc84`,
[тест](../../experiments/usb-mode/test_video_diag_attempt_candidate.py) —
`b751d4de388c2d6df17c10de7480d6563800a35746937c64bbab38a6081b738c`.
По переданному результату независимый verifier подтвердил baseline и два
ARM-теста; вызываемые функции в модели только возвращают управление, их
реальное поведение не проверено. На проверенных флагах CPSR оба вызова
наблюдались ровно по одному разу с сохранёнными входами и CPSR. По
независимому disassembly: одна попытка LDREX/STREX без обратного spin,
SP восстановлен до tail-перехода.

События `START_POST_ATTEMPT` и `FIFO_CREATE_ATTEMPT` фиксируют только
попытки, не успешное выполнение. Включение только при gate `1`, cold session
без reset; при неудачном lock событие может потеряться без увеличения
счётчика потерь. OFF не гарантирует quiescence, dump может быть torn;
отсутствие события не доказывает отсутствия попытки. Полнота всегда неизвестна,
этот комплект не даёт обещанной полной локализации.

Для будущего сценария предлагаются независимые шаблоны через существующий
autoexec `writel` и штатный `savebin`, без нового reader, worker или custom
shell module: [описание и ограничения](../../experiments/usb-mode/README-video-diag-attempt.md),
[enable](../../experiments/usb-mode/video-diag-attempt-enable.template.ash),
[disable](../../experiments/usb-mode/video-diag-attempt-disable.template.ash),
[export](../../experiments/usb-mode/video-diag-attempt-export.template.ash).
Это не установленный скрипт и не подтверждённый безопасный транспорт.
Независимый verifier не подтвердил полный синтаксис `savebin` через
decompile: `FUNCTION_NOT_FOUND`. Ранее `yi-ghidra` подтвердил точную команду
по raw-инструкциям и usage, не по decompile функции. Шаблоны на устройстве
не выполнялись; это различие не отменяет офлайн PASS сборки и не даёт допуск.
Полные shell/snapshot/compact prototypes ниже остаются исследованиями и не
включены в этот raw. Хостовые HRESULT, готовые кадры и завершение USB-передачи
этим комплектом не измеряются; аппаратный результат и готовность не заявлены.

## Воспроизведение базы и отказ повторного link

По переданному результату exact цепочка stock `c1cde4bc…` → генератор
`523634af…` → local-busy `6b6bffb4…` → marker `38b88f9d…` воспроизведена
побайтно с настоящими Keystone 0.9.2 и Unicorn 2.1.4 на Windows Python 3.12.
Промежуточные outputs, включая `Z:\opencode\yi-baseline-diag.a9s`, временные;
RAM-диск не является долговременным архивом. Привязка исходных артефактов и
полные хеши — в [provenance](../../experiments/usb-mode/results/candidate-source-provenance-20261219.md)
и [manifest маркированного контейнера](../../experiments/usb-mode/results/marked-container-manifest-20261219.json).

Exact marked raw нельзя повторно подать в прежний linker: stock hash guard
отклоняет базу, а `Section` отклоняет занятые области. По переданному
результату [два теста](../../experiments/usb-mode/test_video_diag_link_base.py)
прошли на реальном raw. Их Keystone — stub только для импорта, assembler не
исполняется; эти два теста не являются воспроизведением генератора.

## Packaging — контроль, не диагностический образ

[Упаковщик](../../experiments/usb-mode/results/package-rtos.py),
[тесты](../../experiments/usb-mode/results/test-package-rtos.py) и
[README с командами](../../experiments/usb-mode/results/README-package-rtos.md)
на момент записи — новые файлы рабочего дерева, не опубликованные в HEAD.
По переданному результату selftest с фактическим контейнером 2749r
`b359b100…` и уже содержащимся в нём RTOS дал byte-equal roundtrip и
replacement, остальные восемь секций без изменений; пять отрицательных
проверок прошли. Это проверка упаковки, не диагностическая прошивка.
Локальный manifest и логи этого запуска:
`F:\TEMP\opencode\yi-preserved-20261219\packaging-selftest-2b69d7b411504460b3dfd20395e01e6e\manifest.json`.
Он фиксирует хеш использованной версии builder и конкретные команды; текущие
файлы могут меняться и не обязательно идентичны использованным в selftest.

Ревью выявило P2: возможные изменение финального output и подмена пути
инструмента. По результату автора исправления выполнены: private tool copy
проверяется по hash до и после каждого subprocess, финальный образ повторно
читается после последнего вызова. Переданы **8 PASS**, включая положительный
synthetic и мутации output/tool copy. Независимое повторное ревью подтвердило
исправление P2 и 8 тестов. Затем автор исправил P3 о поздней повторной проверке
parent/control; по его результату 10/10 тестов и selftest actual 2749r прошли.
Независимая перепроверка этого последующего P3 не заявлена.

SHA-256 текущих файлов рабочего дерева:

| Файл | SHA-256 |
|---|---|
| `package-rtos.py` | `a5834ea7eda93884a8daf299bdca1b682162368d4b118431f00edd9d29300ec7` |
| `test-package-rtos.py` | `5a3f2478c752209f1ee73150d705c24b0a1a2cb137e3020e331ec86a1f000f9c` |
| `README-package-rtos.md` | `84465987fa2862314ea29cfb80b51fa138e7d42b0b8b355e50aeddaa98f774e1` |

Два manifest после исправлений, вместе с командами и локальными логами:

- `F:\TEMP\opencode\yi-preserved-20261219\packaging-fixed-same-d6e0dde06c174a5ea4fb78552b4e6e60\manifest.json`;
- `F:\TEMP\opencode\yi-preserved-20261219\packaging-fixed-replacement-2f845a30833645cc81b4742813f63376\manifest.json`.

По переданному результату оба output имеют размер 59 188 220 и SHA-256
`b359b100831e3d888a87cd8afdbc333ab7eacd1404b8fc51a612c8f2c254a716`;
в replacement относительно его входа изменён только RTOS, остальные восемь
секций совпадают. Оба прогона — selftest, не диагностическая прошивка.
Поздний P3 selftest: manifest и логи в
`F:\TEMP\opencode\yi-preserved-20261219\packaging-p3-selftest-8b0eceb1f3e34ea08c90469da29eff7b\manifest.json`;
output имеет тот же `b359b100…`. Команды и условие fixture для полного набора
приведены в README; без fixture часть тестов пропускается.

## Память и события: открытые границы

По Ghidra exact RTOS ARM allocator `0xa03bc77c` получает
`pool=*0xa13a23e4`, указатель на пару `{raw, aligned}`, `size`, `align=0x20`;
status `0` означает успех, возможны положительные ошибки. Release
`0xa03bc7d0` использует `raw` и не обнуляет пару. Существующее состояние
`[0xa03d4fc0, 0xa03d4ff8)` — занятые 56 байт. Частичные ошибки UVC init
не доказывают rollback; безопасные owned sink, pair и lifetime пока не
доказаны. Это статический анализ, не завершённая интеграция allocator.

Start callback `0xa0233340`: при `format != 6` вызывает `0xa02333ac` с
`E2001005(width,height)`. Одного условия `!= 6` недостаточно для независимой
идентификации формата как H.264.

## Изолированный ARM recorder

Автор реализовал relocatable A32 [recorder](../../experiments/usb-mode/video_diag_recorder_arm.py)
с явным указателем state и [тест](../../experiments/usb-mode/test_video_diag_recorder_arm.py).
SHA-256 файлов соответственно
`53828a3796fa4e8c701c6245e96e4a65028d7c9c4e09094bfcb295885d8ef8fe` и
`b7cc9bbe11ac6bf75ec99302f51252cdbc80bde03c34fd51e38aa6a0f896e6b0`
для текущих файлов после исправления P3.
Для предыдущей версии до исправления P3 по результату автора с настоящими
Keystone 0.9.2 и Unicorn 2.1.4 два теста прошли за 0,009 с; блок 160 байт имеет SHA-256
`3d1e748891326b2800a8336188730a50d351980eb3d593c19e91deb04fbe3699`.
State занимает 144 байта, включая 16 пар event/sequence. При default OFF
записей в state нет, но используется 28 байт стека; проверены сохранение
регистров и CPSR, границы, overflow, насыщение счётчика и relocation.

Это не ABI portable C и не интеграция в прошивку. Поддержаны только start и
subscription; нет timestamp, outcome, incomplete и concurrency. Безопасность
адреса и lifetime, SD gate, export и hooks не установлены. Независимое ревью
версии **до P3** в User/SVC не нашло P1/P2 и воспроизвело два теста.
Затем автор исправил boundary P3 и сообщил о трёх прошедших тестах на
новой версии с хешами выше; независимый повтор P3 отдельно не заявлен.
Два независимых PASS не переносятся на конечные файлы после P3.

## Резервирование и модель mapping

В [rtos_link.py](../../experiments/usb-mode/rtos_link.py) добавлены reservations;
по переданному результату [тест](../../experiments/usb-mode/test_video_diag_reservations.py)
прошёл один случай и baseline остался `523634af…`.
[Тест окна](../../experiments/usb-mode/test_diag_writable_window.py) на модели
проверил 256 байт `[0xa064e600, 0xa064e700)` реальными ARM STR/LDR,
MMU и backup/restore. Конец baseline-кода `0xa064e48c`, adaptor 2749r —
`0xa064e4f8`. Это свидетельство модели, не доказательство на устройстве или
ownership/lifetime для интеграции.

## Компактный протокол, snapshot и shell: изолированные опыты

По переданному результату [compact protocol](../../experiments/usb-mode/diag_compact_protocol_test.py)
собран в A32-блок 388 байт и прошёл синтетический тест, включая инъекцию
ошибки STREX, повторную проверку gate и inhibit при неудачном lock команды.
State занимает 156 из 256 байт: первые 144 совместимы с предыдущим recorder,
смещения `+144`, `+148`, `+152` — lock, incomplete, inhibit. Включение
помечает incomplete: при старте посреди потока вывод остаётся UNKNOWN.
Это отдельный опыт, не интеграция.

Standalone [snapshot](../../experiments/usb-mode/video_diag_snapshot_arm.py)
в 316 байт формирует YVD1; по переданному результату
[четыре теста](../../experiments/usb-mode/test_video_diag_snapshot_arm.py)
с injected sink и три авторских теста recorder после P3 прошли. Полнота остаётся утверждением
вызывающего, не доказательством захвата всех событий.
[Shell callback](../../experiments/usb-mode/video_diag_shell_arm.py) в 592
байта принимает `diag on/off/dump` через `argc/argv/r2=print`; по переданному
результату [четыре теста](../../experiments/usb-mode/test_video_diag_shell_arm.py)
прошли с injected control/capture. Capture обязан освободить lock до печати;
ни он, ни реальный firmware transport здесь не реализованы. Отдельный snapshot
не следует считать уже связанным с compact protocol или shell.

## Кандидаты hooks и ограничение размера

По переданному Ghidra-разбору кандидат init hook — `0xa029dd40`,
оригинальная инструкция `580000eb` (`BL 0xa029dea8`), продолжение
`0xa029dd44`; это до task resume `0xa029ddb0`/`0xa029de10`. Предыдущий
`BL` по `0xa029dd3c` должен сохраняться. Поле next последнего top-level
узла `0xa06f3064` обнуляется firmware-инструкцией STR по `0xa029dd38`;
публикация owned node может управляемо записывать его, официальный extension
API для предлагаемого подхода не требуется. Это кандидаты статического
анализа, не проверенная интеграция или доказательство безопасного lifecycle.

FIFO create `0xa02335c4 → 0xa04509dc`: нужно наблюдать статус `r0` и handle,
хотя вызывающий код игнорирует статус. Descriptor peek
`0xa0233470 → 0xa0451960`: handle и `r1` output, поля type `+0x10`, length
`+0x18`; обязательны проверки статуса и указателя, payload не записывать.

Аудит [owned layout](../../experiments/usb-mode/test_diag_owned_layout.py):
резерв кода 264 байта недостаточен для 388 + 592 + capture 316 байт и
trampoline; другие пять хвостов — 4, 4, 8, 8 и 0 байт. Эксперт изучает
уменьшение необязательной legacy-диагностики в собственном генерируемом
коде; произвольные code caves не принимаются. Текущий блокер — бюджет кода
и неинтегрированные адаптеры, а не утверждение об отсутствии ABI.

Инициализация до callbacks и сериализация ещё доказываются; polling одного
MSC-бита как SD gate исключён из-за гонки. ABI создания задачи подтверждён,
но worker не реализован. Эти открытые вопросы не назначают дальнейшей работы:
после FAIL gate ожидается решение владельца.
Worker, SD permission/revoke, hooks, export и host correlation
остаются открытыми ([предыдущий этап](090-video-diag-offline.md)).
Ограниченный контейнер создан; аппаратный STOP сохраняется: установка не
разрешена, PnP-OFF закрыт.
