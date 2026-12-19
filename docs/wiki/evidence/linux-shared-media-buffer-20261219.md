# MEM-01: кандидат одного Live NetFifo payload, RTOS → Linux

**Вердикт автора: MEM-01 не завершён; физическая общность и полный
ownership ещё не доказаны.** Выбран конкретный *один диапазон кадра*
`[A, A+N)` из обычной записи FIFO, не очередь и не 32-байтная RPC-копия
дескриптора. Условная статическая цепочка передаёт `A,N` от RTOS Peek
через RPC в Linux и вычисляет указатель `P=A+delta`; Live callback получает
дескриптор с `P,N` до Remove. Но равенство физической памяти backing этого
`P` и RTOS `A`, а также реальное чтение payload конечным callback здесь
ещё не установлены. Поэтому это **измеренный кандидат общего media buffer,
не доказанный факт конкретного общего физического буфера**, и буквальный
[MEM-01](../../firmware-analysis-plan.md) остаётся OPEN.

## Идентичность и сохранённые источники

* Linux `libambanetfifo.so.1`, `libambamem.so.1`, `liveMediaServer` —
  файлы выбранного v1.10.52 base-tree; исторические размеры и identity по
  [manifest](linux-userspace-manifest-20261219.csv): соответственно
  21008, 5084 и 399776 байт. Идентификаторы по ранее сохранённому manifest:
  `5bf43e501be9bddea62b89724c2fa74fd5251f6a4097f8a279a139f1d37ae090`,
  `e5196b2aceb9a78436e37dad055bff077299415e55822148b1a8887db5197e39`,
  `12ea459be057d8de91b5620495a63fee7bd12818cef4a43a6a8a48e0decbe916`.
  Новое контрольное хеширование не выполнялось.
* Сохранённый экспорт NetFifo —
  `F:\TEMP\opencode\yi-preserved-20261219\linux-live-ipc-208fa709108c4792ada79db06f6bff6c\library-evidence.txt`;
  ниже `L:строки`. Его происхождение и старый импорт —
  [Linux IPC](linux-live-ipc-20261219.md).
* Новый изолированный Linux headless комплект `M` —
  `F:\TEMP\opencode\yi-preserved-20261219\linux-shared-buffer-mem01-20261219`.
  `libambamem-export.txt` получен импортом точного base-tree ELF в новый
  `Mem01Isolated`; headless exit 0, `console.log:101–103` сообщает
  analysis succeeded и запуск `ExportIpc.java`. В логе есть предупреждения
  о декомпиляции искусственных EXTERNAL-блоков; функции библиотеки ниже
  имеют внутренний дизассемблированный код. `live-peek-export.txt` —
  отдельный `-process liveMediaServer -readOnly -noanalysis` существующего
  изолированного Linux-проекта, exit 0; `live-console.log`,
  `live-headless.log`, `live-script.log` и `Mem01LiveExport.java` сохранены.
  PseudoDisassembler читал ограниченный участок; содержащая функция
  `FUN_00014d08` также декомпилирована. Не весь вывод pseudo-disassembly
  следует считать кодом: он включает literal pool.
* RTOS MCP `get_program_info` подтвердил **marked** raw
  `38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`,
  ARM LE v7, mapped `a0100000–a0824f67`. Это не stock RTOS
  `c1cde4bc…`; идентичность конкретных инструкций со stock здесь не
  проверена. Linux export относится к stock rootfs. Сопоставление сторон
  поэтому условно, а не наблюдение установленной пары.

## Почему выбран именно этот payload

На RTOS стороне уже документированный [обычный VideoEnc producer](../frame-queue.md#обычный-videoenc-producer-и-primary-identifier)
`a046ca94`: `a046cb68` читает `input+0x18`, `a046cb78` пишет это как
descriptor `+0x14` (`A`), `a046cae4`/`a046cb10` передают `input+0x24`
в descriptor `+0x18` (`N`), `a046cb7c → a0452254`. Это payload адрес и
длина по ранее исследованному локальному пути; identity именно этого
producer с выбранным NetFifo виртуальным handle остаётся условной.

Выбор track/handle: [media-info](../netfifo-rpc.md#media-info-может-сообщить-primary-identifier)
связывает условный video track `+0x10` с primary identifier; сохранённые
[Linux callbacks](linux-live-media-consumer-20261219.md#условный-статический-контракт)
передают это значение в Create config word 0. [Create ledger](linux-rpc-contract-ledger-20261219.md)
связывает его с RTOS create, но identifier не равен handle и не является
адресом bitstream. Этот маршрут выбирает подходящий FIFO, а не сообщает
адрес кадра в media-info. Адрес и длина ниже приходят отдельно через Peek.

## Измеренное cross-side сопоставление

| Этап | Адреса и поля | Условие и предел |
|---|---|---|
| RTOS RPC procedure 6 → Peek | `a04793a0` устанавливает table entry index 5 на `a0478dc0`; нумерация `proc−1`, см. [NetFifo](../netfifo-rpc.md#различие-init-callback-и-fifo-callback). `a0478dc0 → a0451960(handle,&entry,index)`; на успехе `a0478e4c 142093e5`, `a0478e50 142085e5` копируют `entry+0x14` в reply `+0x14`; `a0478e54 182093e5`, `a0478e58 182085e5` копируют `entry+0x18` в reply `+0x18`. Reply длиной `0x20`; ошибка обнуляет reply и задаёт status 2. | Это копирование **дескриптора**, а не 32 байт содержимого кадра. Другие адреса и байты получены `get_program_info`, `decompile_function_by_address(a04793a0,a0478dc0)`, `disassemble_function(a0478dc0)`; локальные primary anchors приведены здесь. |
| RTOS cache operation | На успешном Peek `a0478e5c`/`a0478e60` загружают тот же `A,N`, `a0478e64 617e00eb → a04987f0(A,N)`. Его декомпиляция вызывает `a04a2568`; в последнем видны cache-maintenance операции и barriers. | Значение операции и необходимость/достаточность для конкретной памяти требуют отдельной трассы и анализа обеих сторон. Один такой вызов не доказывает глобальную синхронизацию или передачу ownership. |
| Linux client Peek | `RT_PeekEntry` `0x11e60`, `L:1156–1218`: `ambaipc_clnt_call(client,6,input,8,reply,0x20,timeout)`. `AmbaNetFifo_PeekEntry` `0x12630`, `L:1952–2041`: на неотрицательном результате копирует reply `+0x14,+0x18` в Linux descriptor как `P=A+state[+0x14]` и `N`; `0x126ac–0x126c4`. | Если `P==0`, возвращает `-2`; при ошибке RT_Peek — нулевой указатель. В `RT_PeekEntry` при первом успешном создании client локальный return изначально `-1` и не переприсваивается нулём при успешном call; не считать все успешные transports одинаковым возвратом wrapper. Значения A и N в runtime не наблюдались. |
| Linux mapping delta | `AmbaNetFifo_init` `0x12070–0x12094`, `L:1354–1377,1508–1517`: после `AmbaMem_init()==0` передаёт `r0=0`, `r1=&state[+0x14]` в `AmbaMem_mmap`. `M/libambamem-export.txt:459–649`: type 0 открывает `/dev/amba_heapmem`, выполняет `ioctl(fd,0x800c9901,&triple)`, затем `mmap64(NULL,triple[2],3,1,fd,0)`. При успехе сохраняет и возвращает `delta=mapped_base-triple[0]`. | Имена device и ioctl извлечены из литералов файла по `0x10a84`, `0x10a88`; type 1 — другой `/dev/amba_dspmem`, его не подставлять вместо type 0. Имеющаяся библиотека не доказывает смысл `triple[0]` как physical address, соответствие RTOS A этому диапазону или адреса/размер конкретного runtime mapping. Семантика `triple[1]` также не установлена. Нулевой результат wrapper сам по себе не доказывает успешный mmap: его error branch после `MAP_FAILED` возвращает 0 без заполнения output. Здесь рассматривается только успешная ветвь. |
| Linux callback и Remove | `liveMediaServer` `FUN_00014d08`: при event `0x04000002` `0x14d84 b6f4ffeb → Peek`, при return 0 проверяет registry по handle; при ненулевом callback передаёт адрес stack descriptor (`sp+0x30`) в 12-байтной callback-структуре на `0x14e18 34ff2fe1`. После возврата callback и unlock вызывает `0x14eb8 d0f3ffeb → AmbaNetFifo_RemoveEnrty`, с handle и count 1. `M/live-peek-export.txt:34–129,225–266`. | Это конкретный условный consumer **дескриптора и указателя**, не доказанное чтение `*P`: target callback и его поведение не разрешены. При failed Peek этот Remove-путь не показан. Дескриптор на стеке нельзя считать долговечным. |
| Remove → RTOS | `L:2187–2224` wrapper формирует два слова; `L:1222–1283` вызывает AmbaIPC proc 8 с input 8 и output 4. RTOS table entry 7 — `a0478f20`, которая условно вызывает `a0451c94(handle,count)` и возвращает status 0 либо error. | Статический порядок callback-return → Remove установлен на Linux-пути; значение Remove как завершения чтения, освобождение физической памяти и запрет последующего использования указателя требуют доказательства нижнего FIFO-протокола и consumer target. |
| Mapping teardown | `AmbaNetFifo_release` зовёт `AmbaMem_release` (`L:1288–1347`). `M/libambamem-export.txt:653–735,819–845`: release вызывает `munmap` для типов 0 и 1; успешный `munmap` использует `triple[0]+delta` и `triple[2]`, затем обнуляет запись. | Это наблюдаемый локальный unmap, не доказательство времени жизни отдельных кадров и не полное право освобождения backing memory. |

## Что передать RTOS аналитику

Один объект исследования — payload FIFO entry `(A,N)` на
`a0478dc0`, поля `+0x14/+0x18`, и его обычный producer
`a046ca94` (`input+0x18/+0x24`). Требуется установить для **той же**
выбранной записи и точной target-пары:

1. происхождение `A`, allocator/region, physical backing и время его
   выделения; равенство адресного домена `A` полю `triple[0]` type 0
   `amba_heapmem` и диапазону `triple[2]` по точному target-драйверу;
2. identity producer base FIFO ↔ handle, полученный через media-info/Create,
   с указанием условий; не путать marked и stock RTOS;
3. writers/readers и смысл `a04987f0(A,N)`/barriers на выбранном пути,
   условия обратного доступа и reuse;
4. нижний контракт `a0451960` / `a0451c94` при count 1, включая срок
   действия payload до/после Remove; в Linux разрешить callback
   `(*(registry+0x18)+0x1c)` и конкретное чтение `P,N`.

Пока не известны численные `A`, `N`, `delta`, реальные identity объектов,
создатель и владелец, подтверждённое физическое сопоставление, полный
протокол синхронизации и runtime. Это не готовый пример полного жизненного
цикла и не доказательство передачи кадров; ни камера, ни USB, ни сеть, ни
ARM-программы не запускались.
