# MEM-01: история ограниченных срезов

Последующее [MEM-01 cache/PTE evidence](../wiki/evidence/mem01-cachemap-20261219.md)
и [outer-cache continuation](../wiki/evidence/mem01-outer-cache-20261219.md)
установили Linux mapping fields, RTOS maintenance, callback writers и
controller init. Исходные no-op callbacks не описывают post-init wrappers.
Completion controller условен на документированную семантику и применимость;
DSP retention/reuse остаётся недоказанным. MEM-01 PARTIAL.
Последующий [threshold caller](../wiki/evidence/mem01-threshold-caller-20261219.md)
показывает wait/retry перед enqueue трёхсловного descriptor на выбранном
статическом пути. [Provenance](../wiki/evidence/mem01-descriptor-provenance-20261219.md)
уточняет три слова; [consumer](../wiki/evidence/mem01-descriptor-consumer-20261219.md)
`a046ab38` читает запись, сдвигает read pointer на 12 с wrap; выбранный
путь переносит byte 5 и слово `+8`, но не доказывает payload retention.
[Два producer candidates](../wiki/evidence/mem01-producer-candidates-20261219.md):
один — дубль сохранённого init, второй — новый deactivation body, не
устанавливающий guard. MEM-01 остаётся PARTIAL. Этот маршрут остановлен
до нового конкретного writer/admission evidence; PDF retries не назначены.
[Linux lifetime slice](../wiki/evidence/mem01-linux-lifetime-20261219.md):
в stock `amba_dspmem_ioctl` `4027f77c` для `0x800c9901` и непосредственном
callee `4002049c` нет прямого per-frame acquire/release/refcount или reuse
guard. Selector 1 формирует пакет `{6,1,external result}`; после внешних
вызовов три слова RAM копируются в output. Их смысл и внешние эффекты
неизвестны: это не доказанный memory-map query и не исключение guard вообще.
Маршрут исчерпан в назначенном scope handler + один callee, внешние вызовы
автоматически не продолжать.
[Linux examples](../wiki/evidence/mem01-linux-example-lifetime-20261220.md):
`example_framer` импортирует известные NetFifo Peek/Remove, независимый
путь не показан. `example_sharepreview` локально публикует индекс `k` в
reader field перед `fwrite` при `k!=0`; следующая итерация перезаписывает
field, обязательный отдельный release сразу после `fwrite` в показанном
body не найден. IPC-вызовы с 1 и 0 не доказаны как release per-frame token;
acquire/release pair, DSP retention и дефект не установлены.
[SharePreview fields](../wiki/evidence/mem01-sharepreview-fields-20261220.md):
helper отображает области из IPC response; только при успешном линейном
mapping и корректных диапазонах поля `k` и reader соответствуют `W1+4`
и `W4+4`. Runtime слова, семантика и связь с RTOS buffer неизвестны.
[Endpoint-ID correction](../wiki/evidence/mem01-preview-id-contract-20261220.md):
Linux client-create и [RTOS registration](../wiki/evidence/mem01-preview-registration-20261220.md)
статически совпадают по `0x1000000c/v1`; прежний Linux ID `0x10000004`
был ошибкой чтения. [Preview buffer origin](../wiki/evidence/mem01-preview-buffer-origin-20261220.md):
на выбранной success-ветви initializer запрашивает две области с alignment
`0x20`, размерами `0x38+3*X*Y` и `8`, где `X/Y` — u16-поля конфигурации;
pool input `C+0` и результаты allocator в runtime неизвестны. Связь или
непересечение с NetFifo/VideoEnc не установлены, DSP retention не доказан.
Координатор остановил preview applicability route на этой границе: allocator
и indirect paths автоматически не продолжать; все безопасные методы не
объявляются исчерпанными. Новую сессию начинать с оставшихся критериев и
нового конкретного evidence, без PDF retry, повторения завершённых bounded
routes и переэкспорта старых результатов. Поведение библиотеки и доставка
остаются неизвестными.
MEM-01 остаётся PARTIAL; авторски 14/20, подтверждено 9/20.
[Завершённый локальный срез libambanetfifo_test](../wiki/evidence/mem01-netfifo-test-lifetime-20261220.md)
описывает условные Peek → чтение или копирование → Remove с тем же handle;
при ошибке Peek Remove не вызывается, а не все ветви читают payload.
Этот локальный контракт не доказывает удержание producer до Remove,
общую coherency или runtime. MEM-01 остаётся PARTIAL; дальнейшее расширение
этого среза остановлено.
