# IPC-01 — RTOS receiver и граница Linux send, 2026-12-19

**Авторский статус IPC-01: COMPLETE_PENDING**, для выбранной нормальной
пары Create и перечисленных ownership-позиций, без независимого аудита.
Продолжение ниже связало точное Linux kernel netlink→RPMsg преобразование
с ранее найденным RTOS receiver. Это условный статический путь, не
наблюдение доставки или исполнения камеры. Прежний PARTIAL и его
неустановленное ребро в первых разделах сохранены как история до
продолжения.

## Источники и метод

RTOS marked image: SHA-256
`38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`,
ARM LE, runtime mapping `a0100000..a0824f67`, file offset = VA−`a0100000`;
Ghidra metadata imageBase `00000000` — не runtime base.
Linux library SHA-256
`582916deab395b95355ce0ab741a83d9a515670060eb12b44ef4b53b9057b004`,
ARM LE, Ghidra base `0x10000`. Предыдущее первичное evidence и Linux
result/Delete: [ipc01-completion](ipc01-completion-20261219.md).

Новые первичные результаты, Java scripts и логи:
`F:\TEMP\opencode\yi-preserved-20261219\ipc01-receiver-20261219\`.
`receiver-edges.txt`, `receiver-transport.txt`, `receiver-payload.txt`,
`receiver-queue.txt` содержат тела и raw-инструкции; `marked-transport-scan.txt`
— воспроизводимый ограниченный поиск. Предыдущий
`ipc01-completion-20261219\rtos-threadpool-worker.txt` содержит полный
callback/worker и `rtos-dispatch-upstream.txt` — регистрацию.
Linux первичный `ambaipc-ipc01-20261219\final-export.txt`.

Ghidra 12.2 headless запущен с `-noanalysis -readOnly` на отдельном
`Z:\opencode\ipc01-completion-20261219\MarkedRTOSCopy`, проект
`MarkedRTOS`, файл `yi-localbusy-v2-2749r-marked.a9s`. Временные функции,
в частности неоформленный callback `a03c84f4` и queue worker `a03c92a8`,
созданы только в процессе и отброшены при выходе. Скрипты принимают путь
экспорта и адреса из сохранённых логов; общий GUI-проект не изменялся.
Первый пробный scan `receiver-scan.txt` относится к **другому** image SHA
`523634af1198d5929cd7e5542fde6e5e95c16016d26789c72fd21ff56acae4c7`
и не используется как evidence этого пакета.

## Receive → service → proc input

Обозначим `X` указателем очереди transport receiver, `N = u16le[X+0xc]`,
`S = X+0x10`, `L = N−0x4c` (для рассматриваемого корректного N).

1. `a03c92a8` вызывает `a03cc9a0(queue,&X,...)`; при отрицательном
   результате выходит. Иначе ищет endpoint по словам `X+4` и `X+0` и
   полям объекта `+0x4c/+0x50`. При совпадении вызывает endpoint `+0x58`
   с аргументами `(endpoint, X+0x10, u16[X+0xc], endpoint[+0x5c], X[0])`:
   инструкции `a03c934c–a03c9370`. ARM `ldrh` на `a03c9364` точнее
   знакового типа в декомпиляции. При другом совпадении с ожидаемым port
   `0x35` и длиной `0x28` обновляется port и подаётся flag; иные случаи
   доходят до освобождения элемента очереди. После callback выполняются
   `a03ccb70`, `a03cca2c` и учёт; затем следующая итерация.
2. `a03c90c8` регистрирует `a03c84f4` в endpoint `a03c9c70`; последний
   устанавливает endpoint `+0x58 = a03c9210`, `+0x5c = a03c84f4`.
   `a03c9210` упаковывает длину и `S` в два слова на стеке и вызывает
   callback. `a03c84f4–a03c8504` передаёт `a03c83d4(S,N−0x4c)`.
   Вычитание выполняется как 32-bit операция, проверку `N >= 0x4c`
   в этих инструкциях не видно; не предполагаем её наличие.
3. `a03c83d4` выбирает зарегистрированный port по `S+0x3c` и по `S+8`
   либо `S+0x10`; при обычном совпадении `a03c84d4–a03c84e4`
   вызывает `entry[+0x6c](entry[+0x68],S,L)`. Именно `cpy r2,r1`
   в начале `a03c83d4` сохраняет длину для хвостового вызова;
   декомпилятор пропускает третий аргумент. Не найденный reply port
   возвращает 0; альтернативный fallback имеет отдельную ветвь в экспорте.
   `a03c87a0` ранее записывает context и callback в эти два поля;
   `a03cabac` регистрирует service callback `a03ca870`.
4. `a03ca870` сохраняет `S,L` в service `+0x33c/+0x340` и сигналит.
   Если `service+0x344 == 0`, кладёт `(a03cae84,service)` в
   threadpool ring stride 8; иначе ожидает существующий worker. Затем
   ждёт flag и возвращает. `a03ca6e8` извлекает `(function,argument)`,
   вызывает его и повторяет цикл. Это **локальная очередь заданий**,
   не сам межсистемный транспорт.
5. `a03cae84` копирует `L+0x4c=N` байт из `S` в working record;
   `a03cb054–a03cb05c` вызывает entry индексом `proc−1`, stride 8,
   с input `working+0x39c`. Разница копии/указателя равна `0x4c`:
   выбранная proc видит байты `S+0x4c = X+0x5c`, длиной `L`.
   Для proc 2 зарегистрирован `a0478820`; code branches/worker return
   сохранены в предыдущем полном экспорте.

Это дополняет прежнюю гипотезу: `a1797754` вне image не делает его
содержимое принципиально непрозрачным. `a03c90c8` явно записывает
`a03c86d8` и `a03c83d4` в два слота. Однако соответствующий
**receive**-путь идёт через endpoint и `a03c84f4`, а не требует
предполагать `a03c88f8` входным декодером.

## Сопоставление с Linux и прежний пробел

| Позиция | Linux user-space | RTOS transport receiver |
|---|---|---|
| frame base | `P=B−0x10` в libc `send` | `X` из `a03cc9a0` |
| application | raw copy в `B+0x4c = P+0x5c` | proc input из `X+0x10+0x4c = X+0x5c` |
| lengths, выбранный Create | `L=0x58`, libc count `L+0x5c=0xb4` | при `N=0xa4`: `L=N−0x4c=0x58`, `0x10+N=0xb4` |
| first 16 bytes | Linux `nl_send_pkt` пишет **u32 total** `0xb4` в `P+0`; libc/netlink boundary | queue читает endpoint IDs `X+0/+4`, u16 payload length `X+0xc` |

Арифметика согласуется в терминах размеров и позиции payload, но это
**разные описания envelope**: Linux prefix является user-space netlink
buffer, RTOS prefix — структура полученного transport descriptor.
Не установлено, как Linux kernel/transport передаёт или преобразует
`P+0x10` в `X+0x10`, формирует RTOS IDs и `X+0xc`, и сохраняет ли
поля и байты. Нельзя приравнивать `P` и `X`, утверждать mismatch реальной
пары или end-to-end byte order. Не доказаны фактическое состояние
endpoint, успешная доставка, либо наличие upstream size guards.

Позиции Create и XDR, в том числе word0/word2/word3 и неизвестные
word1/4/5/6/tail, остаются как в таблице предыдущего evidence; новый
путь доказывает RTOS-side относительное расположение, не недостающее
межстороннее равенство значений.

## Ownership и прежнее соответствие критерию

* **Процедура — COMPLETE_PENDING** для выбранной статической пары:
  daemon proc 2 и RTOS registration proc 2.
* **RTOS receiver pointer/length — COMPLETE_PENDING** для показанного
  bounded queue→callback→worker CFG; условия и ошибки выше.
* **Linux Create result → Delete argument — COMPLETE_PENDING** в пределах
  API path и условного daemon tracking record: result H из успешного
  ответа передаётся наружу; Delete сериализует свой входной word,
  daemon сравнивает его с сохранённым record word0. Конкретный внешний
  caller, связывающий два вызова, не установлен.
* **RTOS retained holder — COMPLETE_PENDING** для выбранной global table:
  successful constructor сохраняет H, normal Delete при указанных в
  предыдущем evidence guard/условиях очищает slot. Это не доказывает
  отсутствие других holders, release base/callback или full reclamation.
* **Межсторонняя сериализация — PARTIAL:** отсутствует конкретное ребро
  между Linux user-space `send(P,0xb4)` и RTOS queue `X`, в особенности
  формирование `X+0xc`, endpoint IDs и перенос `P+0x10..+0xb4` в
  `X+0x10..+0xb4`. Метод сменён с поиска таблицы на поиск её writers,
  endpoint callback и временное оформление отсутствовавших функций;
  найденный receive path не устанавливает недостающий Linux kernel edge.

Ни одна из этих статических связей не является запуском firmware, доступом
к устройству или утверждением об общем освобождении ресурсов.

## Продолжение: точное Linux kernel netlink → RPMsg

### Идентичность и артефакты

Исследован непосредственно stock Linux `_part_lnx.a9s` из
`/home/gleb/yi-build-stage2/base-parts/`, 5 762 864 bytes, SHA-256
`d2a56ebe33f42866466b37b4a8ac29cf79a5c60c035ea776c431567ddeec1f7f`.
[INV-01](firmware-payload-manifest-20261219.md#структурная-сверка-stock)
связывает его побайтно со stock container slot 7; указанная там сверка
также установила совпадение восьми не-RTOS секций экспериментального marked
container с base-parts. Linux library и RTOS marked image — те же точные
источники, что выше. Это содержимое файлов, не доказательство установки.
Rootfs inventory содержит 36 `.ko`, в том числе `ambafs.ko`, но отдельного
RPC/netlink transport `.ko` в manifest нет; выбранные router и RPMsg code
здесь непосредственно в монолитном Linux, а не предположительно в модуле.

Raw ARM LE Linux импортирован из отдельного source в отдельный Ghidra 12.2
проект `Z:\opencode\ipc01-kernel-20261219\Ipc01Kernel`, BinaryLoader,
analysis mapping `0x40008000`, file offset `VA−0x40008000`, диапазон
`40008000..40586f2f`, `-noanalysis`. Соответствие mapping подтверждается
согласованностью встроенных kallsyms и raw ARM call targets на исследованных
точках; это не наблюдение активного MMU. Metadata imageBase в export
`00000000` не подменяет заданное отображение блока.
Функции создавались только в изолированном проекте; последующие запросы —
`-readOnly`, отсутствовавшие функции определялись временно. При отсутствии
автоанализа Ghidra иногда объединяет tail-call body с вызывающей функцией:
там для выводов используются отдельные raw инструкции, а не ложная
декомпилированная сигнатура. Предупреждение чтения `40587568` относится
к runtime таблице вне raw mapping; её writers найдены ниже.

Первичные `linux-socket.txt`, `linux-routing-init.txt`,
`linux-kallsyms.txt`, `kernel-init.txt`, `kernel-netlink.txt`,
`kernel-router.txt`, `kernel-reply.txt`, скрипты и `*-log` лежат в
`F:\TEMP\opencode\yi-preserved-20261219\ipc01-receiver-20261219\`.
`ipc01_kallsyms.py` декодирует таблицу имён исходного файла: count 28519,
addresses `40432680`, count `4044e420`, names `4044e430`, token table/index
`40499ab0/40499e50`. Имя и адрес каждой функции подтверждаются собственными
raw-инструкциями экспорта, не служат доказательством по имени отдельно.
Для повторения использовать сохранённые Java scripts, адреса и headless
аргументы из логов; `-loader-baseAddr 0x40008000 -processor ARM:LE:32:v7`.

Публичный **аналог, не исходник target**:
[`sin5678/DJI_Ambarella_Linux`, commit `e27b678e50fcd5836c072365815288ae03e4d6e1`](https://github.com/sin5678/DJI_Ambarella_Linux/tree/e27b678e50fcd5836c072365815288ae03e4d6e1/arch/arm/mach-ambarella/ambalink).
Вербатим выбранные `data_handler`, `aipc_router_send`,
`rpmsg_rpc_send_tx` и `rpmsg_rpc_init` сохранены в
`public-sdk-excerpts.txt`; их сходство помогает именованию, но
эквивалентность всего исходного дерева или сборки target не установлена.
Решающие выводы ниже опираются на target raw bytes.

### Рёбра и условия нормального Create

Обозначим Linux user-space nlmsghdr `P`, после kernel copy тот же набор
байтов — `Q`, сервисную структуру `S=Q+0x10`, новый RPMsg frame `X`.

1. `libambaipc` `nl_open_socket` `00012a6c–00012a90` вызывает
   `socket(0x10,3,0x19)` = `AF_NETLINK`, `SOCK_RAW`, protocol 25.
   `bind` получает 12-byte sockaddr с family 16 и нулевыми port/groups;
   при переданном output pointer `getsockname` возвращает присвоенный
   netlink port ID. `ambaipc_clnt_create` открывает два таких socket,
   daemon выбирает `ambaipc_clnt_create(1,0x10000004,1)`.
   `00012428` обнуляет service message type в client state `+0x48`;
   `00012690` сохраняет host argument 1 в state `+0xd`.
   На обычном Create `00012840–00012888` эти поля копируются в `S`,
   пишет proc 2, затем копируются 88 application bytes.
2. `aipc_nl_init` `4052cf14–4052cf58` создаёт kernel netlink protocol 25
   с callback `4001f004` и регистрирует slot 0 для Linux. Точный
   `__netlink_kernel_create` `40329640` переносит callback из cfg+8
   в socket+`0x1ac`. `netlink_sendmsg` `4032a014` выделяет skb, вызывает
   `skb_put` и `memcpy_fromiovec` на заданный userspace count, затем
   `netlink_unicast` `40329dbc`; при kernel socket последний вызывает
   зарегистрированный callback с skb (`40329ec0–40329ee8`,
   полный CFG в `kernel-netlink.txt`). Это нормальный путь при успешных
   copy/lookup; отказы возвращают ошибки и не являются доставкой.
3. `data_handler` `4001f004–4001f010`: `Q=skb[+0xa4]`,
   `S=Q+0x10`, `N=u32le[Q]−0x10`; tail-call
   `aipc_router_send(S,N)`. Для Create `u32le[P]=0xb4`, поэтому
   `N=0xa4`. Первый 16-byte netlink header в RPMsg payload **не копируется**.
   Router `4001f044–4001f07c`: при `S+0x3c == 0` выбирает
   `host=u8[S+1]` и проверяет ненулевой port `u32[S+0x10]`; иначе
   выбирает reply host/port из `S+0/+8`. При host 1 и ненулевом
   разрешённом service port берёт slot 1 таблицы `40587568`; отсутствующий
   port/slot идёт в error/log return, не в передачу.
4. `rpmsg_rpc_init` `4052cf7c–4052cf94` записывает функцию
   `4001f2a0` через `aipc_router_register_xprt(1,...)`; регистрация
   `4001f014–4001f030` копирует 4-byte target в `40587568+4`.
   `rpmsg_rpc_probe` при совпадении имени канала сохраняет `rpdev`
   в `40587570`. При ненулевом канале `rpmsg_rpc_send_tx`
   `4001f2a0–4001f2ec` записывает timer в `S+0x38`, затем вызывает
   `rpmsg_send_offchannel_raw(rpdev,rpdev[+0x100],rpdev[+0x104],S,N,1)`.
   При нулевом канале возвращает без передачи. Значения endpoint addresses
   динамические; числовую идентичность без runtime не предполагаем.
5. `rpmsg_send_offchannel_raw` `402f3824` при допустимой длине и
   полученном buffer собирает **новый** 16-byte RPMsg header:
   `X+0` = LE32 source endpoint, `X+4` = LE32 destination endpoint,
   `X+8..0xb` = 0, `X+0xc..0xd` = LE16 `N`,
   `X+0xe..0xf` = 0 (`402f3ad8–402f3b48`).
   `402f3b4c` вызывает `memcpy(X+0x10,S,N)`, затем готовит scatterlist
   с `N+0x10`, добавляет элемент очереди и при успехе kick; остальные
   ветви и return сохранены целиком. При `N=0xa4` длина кадра `0xb4`.
   Ошибка очереди/отсутствие buffer/неготовый endpoint не означают доставку.
6. На выбранном RTOS receiver описанные выше
   `a03c92a8 → a03c9210 → a03c84f4 → a03c83d4 → a03ca870 →
   a03cae84 → a0478820` используют `X+0x10`, LE16 `X+0xc`,
   вычисляют `L=N−0x4c` и передают application input
   `X+0x5c`. Это условное соответствие записи и чтения одного доставленного
   RPMsg frame, **не утверждение физической доставки**.

| Позиция | Установленное преобразование |
|---|---|
| `P[0..0xf]` | netlink header, не RPMsg header; его length word используется для `N`, остальные байты не копируются как RPMsg header |
| `P[0x10..0x5b]` | 76-byte RPC/service block передаётся в `X[0x10..0x5b]`, кроме записи kernel timer в service `+0x38` = `P/X+0x48`; исходный send buffer и skb/RPMsg buffer — разные объекты |
| `P[0x5c..0xb3]` | 88-byte application copy сохраняется в `X[0x5c..0xb3]` на показанном условном normal path; RTOS proc sees those 88 bytes, если frame доставлен и выбран endpoint. В частности, proc2 reads words `+4,+0x10,+0x14,+0x18`; см. исправленные строки [ledger](netfifo-cross-system-contract-20261219.md#сопоставление-полей-каждая-исследованная-позиция) и primary `constructor-export.txt:1293–1343`. |
| `X+0xc` | `0xa4`, сумма service header `0x4c` и application length `0x58`; RTOS вычитает `0x4c` |
| Create words 0..6 и tail | raw application byte-copy path условно связан через Linux kernel/RPMsg и RTOS input; RTOS proc2 чтение `+4,+0x10,+0x14,+0x18` и дальнейшие ограниченные переносы/выборы подтверждены primary `constructor-export.txt:1293–1343` и перечислены в [исправленном ledger](netfifo-cross-system-contract-20261219.md#сопоставление-полей-каждая-исследованная-позиция). Предыдущие утверждения «reader отсутствует/не установлен» для этих четырёх позиций исторически superseded аудитом FAIL IPC-01 (2026-12-20). Значения/semantic names и ownership не выводятся из этих инструкций. |
| reply H | RTOS success записывает 4-byte H; обратный RTOS `a03c86d8` передаёт `reply_len+0x4c`; Linux `rpmsg_rpc_recv` routes service packet, `aipc_nl_send` `4001ee70–4001eea4` копирует его в новый netlink payload, client `nl_recv_pkt` и bounded memcpy передают результат daemon. Все шаги условны на normal reply и matching ports |

Kernel явно меняет timer в service header, поэтому утверждать полное
побайтовое равенство **всех** 164 service+application bytes нельзя.
Изменённая позиция не входит в 88-byte application buffer. Сохранение
raw application bytes — не утверждение, что неизвестные 16 tail bytes
имеют определённое значение или что внешний XDR сам используется на
внутреннем RPMsg. Различие первых заголовков — штатное преобразование,
не несовместимость пары.

### Итог

* **Процедура, расположение и длины — COMPLETE_PENDING** по точным
  Linux/RTOS инструкциям, при зарегистрированном канале и успешной передаче.
* **Сериализация и исследованные позиции — COMPLETE_PENDING:** normal
  path связывает raw 88-byte application copy с RTOS input и отдельно
  описывает отличия envelope, timer и неустановленные значения.
* **Исследованный ownership — COMPLETE_PENDING:** Linux result/list/Delete
  и RTOS H/table/условное удаление slot по предыдущим разделам. Сторонние
  holders и полная reclamation не заявляются и не являются дополнительным
  условием этого выбранного контракта.
* **IPC-01 — COMPLETE_PENDING авторски**, не `DONE`: независимый итоговый
  аудит ещё не проводился. Runtime delivery, restart и прочие пути не
  установлены; ни аппаратных действий, ни запуска target не было.
