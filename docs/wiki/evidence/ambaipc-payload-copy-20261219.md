# IPC-01: новый headless-срез libambaipc, 2026-12-19

## Результат и граница

Для выбранного daemon proc2 подтверждён **условный raw byte copy 88-байтного input buffer в исходящий send buffer**, а не XDR-сериализация на этом ребре. Затем `nl_send_pkt` передаёт `send` указатель на начало отдельного envelope и длину `0x58+0x5c = 0xb4` (180) байт; исходный 88-байтный payload расположен на смещении `0x5c` от этого указателя. Это размеры буфера, переданного libc `send`, не доказательство доставки, содержимого ядра/transport framing, получения RTOS или успешного вызова.

Доказательство зависит от обычной семантики динамически разрешённого `memcpy` и выбранного ранее callsite daemon с `input_len=0x58`, не от предположения о byte order из ELF. На исследованном пути перед вызовом `send` не видно пословной обработки payload между `memcpy` и передачей; первый экспорт не доказывает свойства альтернативных interposed библиотек, содержимого неинициализированных байт или состояния буфера в runtime. Сопоставление памяти получателя и ownership остаются открыты; IPC-01 целиком не закрывается.

## Идентичность и среда

Источник: `\\wsl.localhost\Ubuntu-22.04\home\gleb\yi-build-stage2\base-tree\usr\lib\libambaipc.so`. Размер 15272, SHA-256 `582916deab395b95355ce0ab741a83d9a515670060eb12b44ef4b53b9057b004`, совпадает со строкой `usr/lib/libambaipc.so` в [ELF manifest](linux-userspace-manifest-20261219.csv). Копия в `Z:\opencode\ambaipc-ipc01-20261219\libambaipc.so` измерена тем же SHA. Связь base-tree с точным stock RFS — существующее INV-01 evidence, не readback камеры. Зависимость daemon и его proc2 с `0x58`/`4` — ранее сохранённый [межсистемный контракт](netfifo-cross-system-contract-20261219.md); новое измерение здесь — реализация нижней библиотеки.

Это **новый отдельный Ghidra 12.2 headless project** `Z:\opencode\ambaipc-ipc01-20261219\AmbaIpcIsolated`, не GUI/shared RTOS. ELF loader: `ARM:LE:32:v8`, compiler `default`, Ghidra image base `0x10000`; адреса — адреса анализа, не runtime VA. Импорт с анализом exit 0, `ambaipc_clnt_call` успешно декомпилирован. Последующий отдельный read-only `-process -noanalysis` с тремя функциями — exit 0, все три `DECOMPILE OK`. Ghidra language не является подтверждением hardware revision.

## Инструкции и привязка

API: `ambaipc_clnt_call` `0x1277c`, input pointer `param_3`, input length `param_4`, output pointer `param_5`, output capacity `param_6`. В сохранённом export видны конкретные ARM raw instructions и references:

| Адрес | Raw bytes | Условный эффект в исследованной цепи |
|---|---|---|
| `0x1279c` | `0290a0e1` | сохраняет входной `r2`/pointer в `r9` |
| `0x127a0` | `0370a0e1` | сохраняет входной `r3`/length в `r7` |
| `0x12840..0x12850` | см. export | `memcpy` 0x4c байт envelope в рабочий буфер; не application input |
| `0x12858` | `0910a0e1` | `r1 = r9` — application input source |
| `0x1285c` | `0720a0e1` | `r2 = r7` — input length |
| `0x12870` | `4c0083e2` | `r0 = buffer+0x4c` — destination |
| `0x12878` | `d4f9ffeb` | `bl 0x10fd0`, target symbol `memcpy` |
| `0x1287c..0x12888` | см. export | `nl_send_pkt(handle,buffer,input_len)` |
| `0x12b2c` | `5c4082e2` | send length = input length + `0x5c` |
| `0x12b44` | `104021e5` | указатель send = buffer−`0x10`; по нему пишется общая длина |
| `0x12b54` | `89f9ffea` | tail transfer через PLT к `send` |

`readelf.txt`: импорт `memcpy@GLIBC_2.4`, `send@GLIBC_2.4`, `recv@GLIBC_2.4` и jump-slot relocations. Анализ использует вызовы по символам, не декомпиляцию или исполнение libc. Смещения `0x4c` и `0x5c` относятся к **разным базам**: `(buffer+0x4c)−(buffer−0x10)=0x5c`; для length `0x58` область payload `[0x5c,0xb4)` относительно указателя send занимает 88 байт. Перед этим идут `0x5c` байт envelope; семантика всех его полей, включая первые 16 байт, не установлена. Byte order каждого header-поля отдельно не классифицировался.

При стандартном контракте `memcpy` порядок байтов input в указанной копии сохраняется. Это не обобщение на все пути, не установление значений bytes 28..87 и не гарантия фактической отправки. В `nl_send_pkt` результат `send` не анализируется в показанной декомпиляции: успешная доставка отсюда не следует.

Дополнительно `nl_recv_pkt` `0x12b58` вызывает `recv` с буфером `buffer−0x10`, длиной `capacity+0x5c` (`0x12bc8..0x12bd8`); при положительном результате возвращает количество за вычетом `0x5c`. В `ambaipc_clnt_call` при соответствующих условиях выполняется `memcpy(output, buffer+0x4c, min(received, output_capacity))` на `0x12928`. Непроверенные error/short-receive и interposition случаи не трактуются как доказательство корректного ответа. Граница изучения — libc `send`/`recv`; внутренняя реализация libc, syscall/kernel/socket peer и RTOS транспорт не исследованы.

## Артефакты и воспроизведение

Исходный полный отчёт `report.md` и `final-export.txt` сохранены в `F:\TEMP\opencode\yi-preserved-20261219\ambaipc-ipc01-20261219\`. Export содержит raw инструкции, ссылки, доступные 4-байтные literal reads, decompile и имена targets; `readelf.txt` содержит ELF metadata/relocations. Скрипт `ExportAmbaIpc.java`, import/process `console-*.log`, `ghidra-*.log`, `script-*.log` также сохранены здесь. Initial passes не заменяют итоговый `final-export.txt`. Перед финальным проходом script дополнен выводом имён targets и четырёх байтов по доступным read-references; исходный import использовал предыдущий вариант. Project повторно не импортировался.

Основные команды из сохранённого отчёта (PowerShell; целевые каталоги созданы заранее, источник скопирован отдельно):

```powershell
$z='Z:\opencode\ambaipc-ipc01-20261219'
$f='F:\TEMP\opencode\yi-preserved-20261219\ambaipc-ipc01-20261219'
& 'E:\Soft\ghidra_12.2_PUBLIC\support\analyzeHeadless.bat' $z AmbaIpcIsolated `
  -import "$z\libambaipc.so" -scriptPath $f -postScript ExportAmbaIpc.java `
  "$f\client-export.txt" ambaipc_clnt_call -log "$f\ghidra-import.log" `
  -scriptlog "$f\script-import.log" -max-cpu 2
& 'E:\Soft\ghidra_12.2_PUBLIC\support\analyzeHeadless.bat' $z AmbaIpcIsolated `
  -process libambaipc.so -readOnly -noanalysis -scriptPath $f `
  -postScript ExportAmbaIpc.java "$f\final-export.txt" `
  ambaipc_clnt_call nl_send_pkt nl_recv_pkt -log "$f\ghidra-final.log" `
  -scriptlog "$f\script-final.log" -max-cpu 2
```

Для повторения выбрать новые output/project пути, не перезаписывать данный комплект. При сохранении этого документа новые проверки, ревью, хеширование, ARM-код и устройство не запускались.
