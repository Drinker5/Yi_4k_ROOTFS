# LNX-02: итоговая проверка рёбер A–K, 2026-12-20

**Вердикт: PASS** для статического критерия Create → daemon IPC и
заявленных ниже рёбер. Это не утверждение о доставке или runtime.
Предыдущая переданная проверка verifier о 29 anchors не использована как
собственный журнал: здесь 29/29 проверены заново.

Источники — [ledger](linux-rpc-contract-ledger-20261219.md), его сохранённые
полные Ghidra exports `E` и два файла `base-tree`: L
`usr/lib/libambanetfifo.so.1`, D `usr/bin/AmbaNetFifoDaemon`. Повторно
вычисленные SHA-256 совпали с ledger:
L `5bf43e501be9bddea62b89724c2fa74fd5251f6a4097f8a279a139f1d37ae090`,
D `68c71767326a783c0071beae8f1ad47e1f77efa848c5944bd33b15514cc69f40`.
`readelf -lW` подтвердил для проверенных исполняемых областей mapping
Ghidra VA − `0x10000` = file offset. Адреса ниже — Ghidra VA; file offsets
получаются этим правилом только в этих областях.

Независимая содержательная сверка ниже выполнена вручную по инструкциям и
ветвлениям существующих exports; она не является автоматическим доказательством
правильности декодирования всех инструкций. Скрипт дополнительно сохранил
555 строк: ребро, исходный ELF, export, VA, offset, четыре исходных байта и
текст инструкции экспорта; проверил непрерывность выбранных диапазонов,
29 anchors, 11 literal words, исходные хеши и program headers.

| Ребро | Заявленное поле, guard и результат → конкретные инструкции | Вердикт |
|---|---|---|
| A | L init: `0x12174–0x1217c` проверяет предыдущую инициализацию; `0x12198–0x121b4` передаёт `host,0x50000001,1,transport` в `clnt_create`, сохраняет client в state `+0x10`, ветвится при нуле. Строки host/transport не разрешены. `library-evidence.txt:1430–1453`. | PASS |
| B | L Create `0x122c0–0x122fc` копирует семь слов `+0..+0x18` в stack; `0x12300–0x12334` lock state `+0x38`, вызывает stub с config/result/client `+0x10`, unlock, ненулевой status → `clnt_perror`, возвращает stack-result. На ошибке инициализация result не гарантирована. `library-evidence.txt:767–775,1587–1651`. | PASS |
| C | L stub `0x13278–0x132bc`: proc 1, config XDR `0x13360`, config, result XDR `xdr_u_int`, result, два слова timeout; косвенный вызов через client `+4`, ops `+0`; epilogue сохраняет возвращённый `r0`. `library-evidence.txt:3313–3341`, `library-final.txt:3–43`; relocation-оговорка ниже. | PASS |
| D | L XDR `0x13360–0x134fc`: проверка `x_op`, inline `0x1c`, семь `rev` и слов `+0..+0x18` в порядке, обратный decode; при отсутствии inline семь вызовов `xdr_u_int`, первый отказ → 0, успех → 1. Payload 28 байт, не RPC framing. `library-final.txt:43–147`. | PASS |
| E | D `main`: `0x11230–0x11244` создаёт UDP transport и проверяет null; `0x11248–0x11264` регистрирует program `0x50000001`, version 1, dispatcher `0x11f94`, аргумент `0x11`, проверяет результат; ошибка → exit. `daemon-evidence.txt:934–961`, `daemon-final.txt:3–10`. `0x11` не объявляется портом. | PASS |
| F | D dispatcher `0x11f94–0x120d0`: request `+8`, proc 1 → handler `0x11abc`, config XDR `0x12128`, result XDR PLT `0x111d4`; 28-byte args обнулены. Decode failure → ошибка без handler; handler return **>0** → send, при отказе send — system error; затем freeargs/freeresult, отказ freeargs → exit(1). `daemon-final.txt:11–144`, `daemon-config.txt:259,319,535`. | PASS |
| G | D XDR `0x12128–0x122c4`: те же семь u32 и 28 байт, inline encode/decode с `rev`, либо последовательный внешний `xdr_u_int`; отказ прерывает с 0, успех даёт 1. `daemon-config.txt:535–645`. | PASS |
| H | D handler `0x11ad4–0x11af8` пишет result 0 и при отсутствии state `+8` вызывает init; `RT_NetFifo_init` `0x11604–0x11650` использует существующий handle или создаёт `(1,0x10000004,1)`, сохраняет его в `+8`, при нуле возвращает −1, иначе 0. Слова data VA `0x22ae8–0x22af0` проверены по соответствующему data PT_LOAD. `daemon-config.txt:319–342,720–745`, `daemon-evidence.txt:1414–1451`. | PASS |
| I | D `0x11afc–0x11b28`: `ambaipc_clnt_call(handle,1,NULL,0,buffer,0x58,timeout)`; `0x11b2c–0x11b4c` при status != 0 и новом handle (`r6=-1`) завершает с result 0, при прежнем (`r6=0`) может продолжить. Полная инициализация buffer не утверждается. `daemon-config.txt:325–362`. | PASS |
| J | D `0x11b50–0x11b8c` копирует config `+0..+0x18` в первые 28 из 88 байт; `0x11b90,0x11bd4–0x11be0` проверяет handle и init; `0x11b94–0x11bc8` вызывает proc 2 `(handle,2,buffer,0x58,&out,4,timeout)` и различает status 0/ошибку. Остальные 60 байт и нижнее framing не установлены. `daemon-config.txt:363–405`. | PASS |
| K | D `0x11bfc–0x11c00` копирует четырёхбайтный out в result до `QuerySD(config[3])` и возможного `malloc(0x10)`; их ошибки не сбрасывают result; `0x11c74` возвращает handler 1. Dispatcher `0x12034–0x12068` при положительном handler передаёт result с `xdr_u_int` в reply. `daemon-config.txt:406–438`, `daemon-final.txt:51–64`. | PASS |

## Артефакты и точность

`F:\TEMP\opencode\yi-preserved-20261219\lnx02-final-verification-20261220\`:
`verify.py`, `commands.txt`, `edges.json` (все 11 ручных вердиктов с
основаниями), `primary-instructions.csv`, `anchors.json`, `literals.json`,
`span-check.json`, `source-check.json`, `readelf-*.txt`, `result.json`,
`run.log`, `exit-code.txt`. Итоговый запуск: exit **0**, 29/29 anchors,
11 literal checks, отсутствующих адресов и ошибок 0.

Первый пробный запуск ошибочно сопоставил два **сырых** слова L с
релокированными адресами Ghidra и завершился exit 1; его журнал и значения
сохранены как `run-initial-relocation-error.log` и `initial-literals.json`.
`readelf -rW` показал `R_ARM_RELATIVE` по `0x32c8` и `R_ARM_ABS32` по
`0x32cc/0x32d0`: сырые addends соответственно `0x45c8,0,0`, а не адреса
Ghidra. Исправленная проверка отдельно проверяет raw words, relocation types
и символы; фактическое разрешение внешних символов в runtime не заявляется.

Не проверялись исполнение target, фактическая доставка, смысл всех семи слов,
содержимое остальных 60 байт, transport framing и межсистемный ownership.
План и иные документы этим отчётом не изменяются.
