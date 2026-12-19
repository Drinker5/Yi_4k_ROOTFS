# Headless Ghidra: NetFifo create, 2026-12-19

## Идентичность и границы

Из `\\wsl.localhost\Ubuntu-22.04\home\gleb\yi-build-stage2\base-tree`:
`usr/lib/libambanetfifo.so.1`, 21008 байт, SHA-256
`5bf43e501be9bddea62b89724c2fa74fd5251f6a4097f8a279a139f1d37ae090`;
`usr/bin/AmbaNetFifoDaemon`, 12372 байта, SHA-256
`68c71767326a783c0071beae8f1ad47e1f77efa848c5944bd33b15514cc69f40`.
Оба совпадают с [manifest](linux-userspace-manifest-20261219.csv).
Копии проанализированы в `Z:\opencode\yi-live-ipc-20261219`,
проект `LiveIpcIsolated.gpr`, не MarkedRTOS и не GUI. Оба импорта:
фактический exit `0`, log `Analysis succeeded`, `Save succeeded`,
`Import succeeded`; Ghidra 12.2, ELF loader, автоматически выбранный
`ARM:LE:32:v8`, compiler `default`, image base `00010000`. Это идентичность
языка анализа Ghidra, не утверждение о требуемой ревизии аппаратного ARM.
Есть предупреждения декомпиляции искусственных EXTERNAL-блоков; они не
относятся к приведённым телам внутренних функций.

`ExportIpc.java` SHA-256 `eaa6e5c036eb544864fc6c31f8b94a7b0ec501d327794e5897d32edabf4aa96f`;
`library-evidence.txt` `7aedfff290e5bdf83e0ff68d6f36e9ec90d1588300abc5c63280a0172657cdf0`;
`daemon-evidence.txt` `608454bd0af655e79f52b1d96fcbbf6f15ab1f6134eba23f86e3d8a8a135cf49`.
Скрипт, полные дизассемблирования, декомпиляция, экспортированные/внешние
символы и xrefs, stdout и логи сохранены также в постоянном каталоге F:,
указанном ниже. Внешние символы в экспорте могут иметь xrefs
на PLT/thunk, а не непосредственно на каждый callsite.

## Фактические фрагменты

Библиотека `AmbaNetFifo_init` `0x12040`, decompile:
`clnt_create(DAT_000122ac,0x50000001,1,DAT_000122a8)`. Значения hostname и
строки транспорта через эти указатели здесь не разрешены. До этого функция
также создаёт отдельный stream socket и делает `connect`.

Библиотека `AmbaNetFifo_Create` `0x122b8` копирует слова с offsets
`0,4,8,0xc,0x10,0x14,0x18`, блокирует mutex и вызывает
`ipc_netfifo_create_1(&local_2c,&local_30,client)`. В stub `0x13278`:

```text
000132a0 mov r1,#0x1
000132b8 ldr r5,[r4,#0x0]
000132bc blx r5
```

Decompiler: `(*(code *)**(undefined4 **)(param_3 + 4))(param_3,1,...);`.
Отдельный delete stub `0x132d4` использует `mov r1,#0x2`.
`xdr_IPC_NETFIFO_CFG_s` `0x13360`: inline длина `0x1c`, семь слов с
`rev`; fallback семь `xdr_u_int`. Связь через литеральные указатели
разрешена ниже.

Демон `main` `0x11210`:

```c
pmap_unset(0x50000001,1);
__xprt = svcudp_create(-1);
svc_register(__xprt,0x50000001,1,DAT_00011304,0x11);
LU_Netfifo_init();
svc_run();
```

`DAT_00011304` — dispatcher-указатель, его цель разрешена ниже.
`0x11` передаётся параметром регистрации; не считать это доказательством
фиксированного UDP-порта. Экспорт демонa содержит
`ipc_netfifo_create_1_svc` `0x11abc`, тело:

```c
ambaipc_clnt_call(piVar1[2],1,0,0,&local_78,0x58,...);
local_78 = *param_1; /* далее param_1[1] ... param_1[6] */
ambaipc_clnt_call(piVar1[2],2,&local_78,0x58,&local_7c,4,...);
*param_2 = local_7c;
SocketSvc_QuerySD(param_1[3]);
```

Вызовы ветвятся по состоянию и ошибкам; присваивание результата и QuerySD —
только на успешной ветке второго вызова. Назначение полей и содержимое
остальных байтов `0x58` не установлены. `LU_Netfifo_init` `0x11d80`:
`ambaipc_svc_register(0x20000004,1,DAT_00011e80,&local_20,1)`,
затем при успехе `SocketSvc_init(0x26aa,0x10,0x80)`.
Это регистрация другого сервиса, не доказанный адрес вызываемого RTOS server.

## Повтор

После копирования и проверки хешей на Windows, создать новый пустой каталог
`$d` и сохранить в него `ExportIpc.java` из указанного постоянного каталога.
Для каждого из двух файлов, с разными именами выходов, выполнено:

```powershell
& 'E:\Soft\ghidra_12.2_PUBLIC\support\analyzeHeadless.bat' $d 'LiveIpcIsolated' `
  -import "$d\AmbaNetFifoDaemon" -analysisTimeoutPerFile 600 `
  -scriptPath $d -postScript ExportIpc.java "$d\daemon-evidence.txt" `
  -log "$d\daemon.log" -scriptlog "$d\daemon-script.log"
$LASTEXITCODE
```

Для библиотеки заменить имя ELF и префиксы output на `libambanetfifo.so.1`
и `library`. В фактических командах stdout/stderr также перенаправлены в
соответствующие `*-stdout.log`, exit записан в `*-exit.txt`. Повтор требует
скрипта из постоянного каталога; проект и ELF не добавлены в git.
Камера, USB, ARM-исполнение, загрузка SDK и общий Ghidra backend не использовались.

## Уточнение: диспетчер и проксирование Create

Постоянный каталог фактических экспортов, исходников скриптов, первых и
повторных журналов, exit-файлов и хешей входов:
`F:\TEMP\opencode\yi-preserved-20261219\linux-live-ipc-208fa709108c4792ada79db06f6bff6c`.
Первоначальный `SHA256SUMS-initial-57.txt` SHA-256
`95b8493414592d91be6d798b5d2375dfb6345c0391e1618c6d51f3f09c55a500`;
он содержит хеши 57 файлов исходного набора. Обновлённый `SHA256SUMS.txt`
SHA-256 `c38426b8a64bac197f0d6c95d7cb0d2ab11bda741491eb4fa657b1354e2f57a3`
содержит 75 файлов, включая сохранённый исходный манифест, кроме себя.
Исходные ELF в этот каталог не копировались, хеши копий приведены в
`source-elf-sha256.txt`. Проект не копировался.

Повторные анализы выполнены `-process ... -readOnly -noanalysis`: временное
создание функции в памяти позволило прочитать ранее нераспознанный dispatcher,
в проект оно не сохранялось. Первый запуск `ResolveIpc.java` **не удался**:
ошибки компиляции API видны в `*-resolve-stdout.log`, хотя process exit был 0.
Исправленные `*-final-stdout.log` и `daemon-config-stdout.log` не содержат
script error, exit 0. `daemon-config.txt` и `library-final.txt` содержат
фактические данные памяти Ghidra, references, relocations и декомпиляцию.

Регистрация `main` загружает literal `0x11304 = 0x11f94`; xref
`0x11258` — параметр `svc_register`. Нулевой Thumb bit: ARM target `0x11f94`.
Там `ldr r3,[r0,#8]`, сравнения процедур и выбор трёх указателей в
регистрах; это ветвление, не массив указателей. Затем `xp_getargs`,
`blx r7` с адресом 28-байтного аргумента, адресом 4-байтного результата и
запросом, и условно `svc_sendreply`; freeargs и freeresult далее.

| RPC proc | literal handler → цель | аргумент XDR | результат XDR |
|---|---|---|---|
| 0 | специальная ветка | — | `xdr_void` через `0x120e0 → 0x1115c` |
| 1 | `0x120e4 → 0x11abc` `ipc_netfifo_create_1_svc` | `0x120e8 → 0x12128` `xdr_IPC_NETFIFO_CFG_s` | `0x120dc → 0x111d4` `xdr_u_int` |
| 2 | `0x120d4 → 0x11ca4` `ipc_netfifo_delete_1_svc` | `0x120dc → 0x111d4` `xdr_u_int` | `0x120d8 → 0x11168` `xdr_int` |

У всех данных указателей цели функций чётные; маскирование Thumb bit не
меняет их. `0x111d4`/`0x11168` — PLT для внешних функций. Клиентский
`ipc_netfifo_create_1` передаёт proc 1, literal `0x132d0 → 0x13360`
`xdr_IPC_NETFIFO_CFG_s`, `0x132cc → 0x250ac` external `xdr_u_int`;
в отличие от серверного PLT адреса внешних символов принадлежат импортному
пространству Ghidra. У обеих реализаций XDR семь `xdr_u_int`, порядок
смещений `0..0x18`, wire 28 байт в XDR network byte order; результат —
одно XDR unsigned word. Семантика каждого поля не выведена из их типа.

`RT_NetFifo_init` `0x11604` загружает `0x11658 → 0x22ae8`
`rt_netfifo_prog` и `ldmia` три слова: `1, 0x10000004, 1`; результат
`ambaipc_clnt_create` сохраняется в объекте по `+8`. При его наличии
`ipc_netfifo_create_1_svc` использует этот handle для процедур 1 и 2.
Процедура 1 запрашивает 0x58 байт; затем семь слов frontend-конфигурации
копируются в первые 0x1c байт буфера; процедура 2 получает этот буфер как
0x58-байтный input и 4-байтный output. На успешной ветке output копируется
в frontend-результат. При некоторых ошибках первого вызова код допускает
продолжение, поэтому полнота и содержимое остальной части не гарантированы.
Внешняя семантика AmbaIPC и условия исполнения здесь не проверялись.

Для сопоставления **переданное координатором из RTOS Ghidra**, не перепроверенное этим
экспортом RTOS: программа `0x10000004` v1, таблица 8-байтных элементов
index 0 `0xa0478744`, index 1 `0xa0478820`, процедуры нумеруются с 1;
последний handler читает идентификатор из input word 0 и возвращает FIFO
handle. Это совместимо с Linux proc 2, но RTOS утверждения и нумерация
основаны на независимом переданном свидетельстве, не на Linux ELF.
Не отождествлять идентификатор входа с результатом-handle.

## Отдельная проверка liveMediaServer

ELF manifest `usr/bin/liveMediaServer` SHA-256
`12ea459be057d8de91b5620495a63fee7bd12818cef4a43a6a8a48e0decbe916`;
Ghidra import autoanalysis exit 0, `Analysis succeeded`, `Import succeeded`,
язык `ARM:LE:32:v8`, base `0x10000`; логи `live-stdout.log`,
`live-import.log`, `live-script.log`, `live-exit.txt`. Он импортирован в тот
же изолированный проект только после разрешения Create dispatcher.
Отдельный readonly экспорт `live-selected.txt` показывает
`FUN_00012668`: xrefs `0x126b8` к `GetMediaStreamIDList`, `0x12728` и
`0x1284c` к `GetMediaInfo`. В одном пути результат списка используется как
аргумент GetMediaInfo; его результат затем проверяется по типам треков.
Это реальный статический caller API, но не Create caller.

`AmbaNetFifo_Create` PLT `0x11f50` в Ghidra не имеет xrefs от иных функций;
есть внешняя ссылка от PLT к import/GOT. Это не доказывает отсутствия
косвенного вызова или кода вне распознанных функций. Связь RTOS
media-info track+0x10 с frontend Create word 0 остаётся открытой.
Повтор выбранных экспортов:

```powershell
& 'E:\Soft\ghidra_12.2_PUBLIC\support\analyzeHeadless.bat' $projectDir LiveIpcIsolated `
  -process AmbaNetFifoDaemon -readOnly -noanalysis -scriptPath $evidenceDir `
  -postScript ResolveIpc.java "$outputDir\daemon-config.txt"
& 'E:\Soft\ghidra_12.2_PUBLIC\support\analyzeHeadless.bat' $projectDir LiveIpcIsolated `
  -process liveMediaServer -readOnly -noanalysis -scriptPath $evidenceDir `
  -postScript LiveCallers.java "$outputDir\live-selected.txt"
```

Для полного восстановления проекта сначала импортировать проверенные ELF,
как описано выше; для liveMediaServer использовать `-import` и
`-postScript LiveCallers.java`. Используйте другой выходной каталог, чтобы
не перезаписывать постоянные оригиналы экспортов.

## Уточнение: bounded поиск Create caller

Цель ограничена ELF `liveMediaServer` с указанным выше SHA-256, не остальными
библиотеками образа. Выполнен `-process liveMediaServer -readOnly -noanalysis`
в отдельном ранее созданном проекте; script `ScanCreate.java`,
`create-scan-v3.txt`, `create-scan-v3*.log` и exit сохранены в F-каталоге.
Exit `0`, script error в stdout отсутствует. `live-readelf-sections-relocs.txt`
содержит дополнительную проверку ELF и не подменяет Ghidra.
Первоначальные логи ошибок не удалены; их хеши из исходного манифеста
повторно совпали до его обновления.

ELF entry `0x123fd` указывает Thumb-вход; значит предполагать A32 для всего
образа нельзя. Отбор использовал **уже распознанные Ghidra инструкции** и
их `TMode`, не интерпретировал данные как инструкции. Среди них 65 530 A32
и 86 Thumb, всего 65 616 инструкций / 262 356 байт. Указанные в экспорте
`CODE_RANGE` — точные непрерывные интервалы и режимы. Ghidra TMode — контекст
анализа, не независимое доказательство каждого участка после косвенных переходов.

| ELF-секция | диапазон включительно | распознанные байты | не классифицировано как инструкции |
|---|---|---:|---:|
| `.init` | `0x11ad0–0x11adb` | 12 | 0 |
| `.plt` | `0x11adc–0x1206f` | 1410 | 18 |
| `.text` | `0x12070–0x586bb` | 260926 | 27406 |
| `.fini` | `0x586bc–0x586c3` | 8 | 0 |

В этих распознанных A32-инструкциях независимая проверка битовых полей
непосредственного перехода дала B 5993, BL 5748, BLX-immediate 2,
совпадений адреса `0x11f50` **0**. При BLX отдельно важна смена режима.
Проверка Ghidra `getFlows` для всех распознанных ARM и Thumb инструкций дала
11 889 direct-flow инструкций, 993 без разрешённой прямой цели и 0
direct-flow попаданий в `0x11f50`. Это включает больше типов переходов, чем
только B/BL/BLX; неразрешённые переходы не названы Create-вызовами.
Не классифицированные 27 424 байта секций — смесь данных и возможно ещё
не распознанного кода; их не декодировали. Итак результат исчерпывающий
**только для перечисленных Ghidra instruction ranges**, не всего ELF.

Релокация Ghidra `0x7cad8`, type 22 / `R_ARM_JUMP_SLOT`, `APPLIED`,
символ `AmbaNetFifo_Create`; чтение GOT отмечено у PLT-инструкции
`0x11f58`, а GOT указывает на искусственный external `0x8317c`. Проверка
выровненных слов Ghidra memory на значения `0x11f50`, `0x11f51`, `0x7cad8`
и `0x8317c`: `.rodata` 14424 слова, `.data` 4660, `.init_array` 3,
`.fini_array` 1 — совпадений 0; `.got` 122 слова — только `0x7cad8 →
0x8317c`. Среди 2466 определённых элементов данных `.text` совпадений нет.
Это поиск точных абсолютных слов и известных Ghidra references, не анализ
относительных таблиц, вычислений адреса, динамических библиотек либо всех
косвенных вызовов. Новый Create caller или заполнение input word 0 не найдены;
связь RTOS media-info track остаётся открытой.

Повтор с восстановленным отдельным проектом и новым выходным каталогом:

```powershell
& 'E:\Soft\ghidra_12.2_PUBLIC\support\analyzeHeadless.bat' $projectDir LiveIpcIsolated `
  -process liveMediaServer -readOnly -noanalysis -scriptPath $evidenceDir `
  -postScript ScanCreate.java "$outputDir\create-scan.txt" `
  -log "$outputDir\headless.log" -scriptlog "$outputDir\script.log"
```

## Независимая выборочная проверка от координатора

Координатор передал итог verifier-сессии
`ses_d71f5f6cbffeuWLQhf2Yb3YbCL`: **PASS для выбранного среза**, не для всей
цепи. До этого нового поиска verifier сообщил 57/57 совпадений исходного
`SHA256SUMS`, отсутствие extra и совпадение трёх ELF; `daemon-final/config`
exit 0 без script error, первоначальные compiler errors сохранены, library
EXTERNAL pcode WARN — предупреждения. Этот PASS относится к исходному набору,
не является независимой проверкой добавленных `create-scan-*`.

По переданному результату verifier, Linux `0x11fa8` сравнивает proc с 1,
ветвь использует `0x120e4 → 0x11abc`; клиент использует `0x10000004`, v1,
proc 2. Отдельный RTOS raw `38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`:
данные/инструкции `0xa0479470/78` и store `0xa04794a0` связывают второй
элемент с `0xa0478820`; worker `0xa03cb054` индексирует proc−1 mod 32,
`0xa03cb058` использует stride 8, `0xa03cb05c` — `BLX`; следовательно,
при proc 2 выбирается entry 1. Это переданное независимое свидетельство;
оно не доказывает полную wire-совместимость, транспорт, достижимость
ветви или выполнение на устройстве.
