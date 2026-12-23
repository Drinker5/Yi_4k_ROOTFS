# Аналитические контракты · архив

Исторические срезы ниже сохраняют их исходные условия; последующие выводы
не следует подменять прежними статусами.

[Итоговый аудит](../wiki/evidence/firmware-plan-final-audit-20261220.md)
завершён 20.12.2026. [Регламент](../analysis-workflow.md) · [состояние](../current-state.md).

**Текущий этап — систематический офлайн-анализ прошивки и wiki.** Владелец
снял прежний STOP исследований в части офлайн-анализа и документации;
аппаратный STOP сохраняется, установка `2750d` не планируется. Уже начата
проверка dispatch `0xe2001005 → start handler`: переданное свидетельство
[исключает прямую атрибуцию](../wiki/evidence/rtos-start-dispatch-20261219.md)
к `0xa011dcb4`. Retry повторяет `0xe2001005`; отдельный callback может
послать `0xd8200001` при условном вызове через RPC 14. Мост от команды
`0x49` через косвенные поля encoder к RPC 14 и start contract остаются
открыты. Активная цель владельца — завершить статический анализ в Ghidra,
не ограничиваясь USB.
[Срез composite callback](../wiki/evidence/rtos-composite-callback-20261219.md)
условно связывает поле `+0x84` с `a021cc7c` и отправкой `0x10010001`;
это не прямой callback NetFifo/RPC 14, косвенная связь не исключена.
[Маршрут `0x10010001`](../wiki/evidence/rtos-event-10010001-route-20261219.md)
условно проходит через очередь до application callback `+0x28`; runtime
target неизвестен и связь с RPC 14 не доказана.
[Регистрация application](../wiki/evidence/rtos-app-dispatch-registration-20261219.md)
условно задаёт target `a01002d0` при начальном `I=0` и сохранности таблицы;
runtime выбор и доставка остаются неизвестными.
[Два условных callback-пути](../wiki/evidence/rtos-event-10010001-apps-20261219.md):
`I=0` возвращает `0xffffffff` без пересылки; при `I=1` событие может
передаваться как команда 5, не непосредственно `0x49`. Выбор `I=1`,
сохранность целевого поля и косвенная связь с RPC 14 не установлены.
[Выбранная ветвь команды `0x49`](../wiki/evidence/rtos-command49-selected-field-20261219.md)
при достаточных условиях достигает composite `O+0x84`; прямой target
отличается от callback RPC 14, но дальнейшая косвенная связь не исключена.
[Источник RPC 14](../wiki/evidence/rtos-rpc14-source-callback-20261219.md)
уточняет условный Linux `ReportStatus(1)` и регистрацию RTOS callback;
связь encoder/start с предшествующей Linux-операцией не установлена.
[Linux guard ReportStatus](../wiki/evidence/linux-reportstatus-create-guard-20261219.md)
уточняет условный GetDefaultCFG/Create перед вызовом и установку флага
после него без проверки результата; связь с `0x49` остаётся открытой.
[Авторский синтез RTOS-02](../wiki/evidence/rtos02-author-synthesis-20261219.md):
не установлено и не исключено происхождение trigger и track metadata Linux
Create от encoder/start по `0x49`. Различие прямых callbacks не исключает
асинхронный мост.
RTOS-02 остаётся PARTIAL, доставка события не наблюдалась.
[Локальная RTOS-очередь события](../wiki/evidence/rtos-local-event-ownership-20261219.md)
уточняет копирование 16 байт, но ошибочно выбранная для MEM-01 очередь не
является доказанным общим RTOS/Linux буфером;
filter, последующие readers и lifetime storage не закрыты.
Последующее [межсистемное payload evidence](../wiki/evidence/shared-payload-ownership-20261219.md)
переводит MEM-01 в PARTIAL: условное отображение и Linux reader уточнены,
но остаются (1) allocator/ring, принадлежность type-0 mapping и физическая
трансляция и (2) identity FIFO handle и удержание producer до Remove.
Прежний локальный выбор сам по себе межсистемный буфер не доказал.
[Userspace](../wiki/linux-userspace.md) теперь имеет
сохранённый manifest 245 ELF: 245 уникальных путей, missing/extra 0,
расхождений полей 0 по повторной сверке Build. Это инвентаризация,
не полный разбор поведения.
Поля encoder остаются открытым отдельным вопросом;
параллельно выполнена ограниченная инвентаризация rootfs и независимая
сверка её указанных измерений. Это не новые аппаратные опыты.
[План этапа](../roadmap/offline.md#текущий-этап-офлайн-анализ-и-wiki).

По результатам [LNX-01](../wiki/evidence/linux-inventory-provenance-20261219.md),
[LNX-02](../wiki/evidence/linux-rpc-contract-ledger-20261219.md) и
[RTOS-03](../wiki/evidence/video-frame-contract-ledger-20261219.md) и
[FWU-01](../wiki/evidence/updater-lifecycle-ledger-20261219.md)
вместе с последующим [IPC-01 receiver/kernel ledger](../wiki/evidence/ipc01-receiver-20261219.md)
действуют следующие границы. FWU-01 ограничен выбранным
channel 0 и непрозрачной границей; `a013efa4` не продолжение sink, который
имеет возвраты в сохранённом CFG. RTOS-03 ограничен
условным трактом; DSP producer, успешность Peek и runtime остаются за
границей доказанного. Уточнён [аргумент USB submit](../wiki/evidence/usb-submit-20261219.md#caller-и-аргументы):
`0x64` вместо ранее указанного `0x100`, единицы неизвестны; прежний
RTOS-04 DONE автоматически не отменяется. Linux RPC ledger не
доказывает runtime, доставку, полную инициализацию 88-байтного буфера или
межсистемный ownership; IPC-01 остаётся отдельной задачей.
Новый [RTOS ledger default configuration](../wiki/evidence/netfifo-defaultcfg-layout-20261219.md)
уточняет соответствующие записи proc 1 и чтения proc 2; Thumb export задаёт
условное обнуление временного T, но не всего O. Доставка и ownership не
установлены. [Новый срез libambaipc](../wiki/evidence/ambaipc-payload-copy-20261219.md)
описывает условное копирование 88 байт до границы libc `send`/`recv`;
доставку и межсистемный ownership он сам не доказывает. На этом прежнем
срезе IPC-01 был PARTIAL; последующий receiver/kernel ledger выше
перевёл выбранную нормальную пару в COMPLETE_PENDING.
[Срез FIFO-конструктора](../wiki/evidence/netfifo-constructor-retention-20261219.md)
уточняет callback `C+0x0c`, найденную ссылку и объект H в ответе; передача
владения, время жизни и release-протокол остаются открыты.
[Срез Delete](../wiki/evidence/netfifo-delete-lifecycle-20261219.md) описывает
условную очистку полей живого H и записи таблицы; нижний release,
callback quiescence, reuse и владение base остаются открыты.
По прежнему решению координатора IPC-01 был `PARTIAL`: авторский контрпример
гипотетического callback-адреса не доказывает несовместимость реальной
пары. Тогдашний остаток — межсторонняя сериализация и ownership выбранных
позиций — сопоставлен в новом receiver/kernel ledger. Runtime и lifecycle
всех ресурсов не заявляются.
Окончательные статусы — в [реестре](../firmware-analysis-plan.md#реестр-задач).

BLD-01 normal handoff relationship — **STOP**: после чтения документов
исполнитель сообщил, что требуемая связь зависит от отмеченной защитной
opaque boundary; её исследование недопустимо. Новых экспортов, ребра или
доказательства отсутствия связи нет; BLD-01 остаётся PARTIAL. Это не
исчерпание всего плана; запретная RTOS02 ветка не возобновляется,
аппаратный STOP сохранён.
