# LNX-02: ledger выбранного Linux Create → daemon AmbaIPC

**Вердикт автора: COMPLETE_PENDING_FINAL_VERIFICATION** для выбранного
статического Linux-пути по [критерию LNX-02](../../firmware-analysis-plan.md):
ниже для каждого заявленного ребра указаны адреса, первичные инструкции,
байтовые якоря, входы, результаты, guards и границы сериализации. Это не
независимое итоговое подтверждение; статус плана и процент здесь не меняются.
[Baseline](firmware-plan-baseline-20261219.md) оставлял именно байты и
guards каждого заявленного wire edge. Внешние вызовы являются границей,
а не доказательством содержимого их реализации.

## Источники и чтение

Основной первичный комплект `E`:
`F:\TEMP\opencode\yi-preserved-20261219\linux-live-ipc-208fa709108c4792ada79db06f6bff6c`.
Файлы `library-evidence.txt`, `library-final.txt`, `daemon-evidence.txt`,
`daemon-final.txt`, `daemon-config.txt` содержат инструкции, декомпиляцию
и значения literals; `ResolveIpc.java` документирует способ извлечения.
Номера строк ниже относятся к этим сохранённым файлам. Первоначальные
неудачные экспорты не используются. Контекст исходных импортов и
верифицированной ранее идентичности — [прежнее evidence](linux-live-ipc-20261219.md#идентичность-и-границы)
и [Linux IPC wiki](../linux-live-ipc.md).

L — `base-tree/usr/lib/libambanetfifo.so.1`, D —
`base-tree/usr/bin/AmbaNetFifoDaemon`; каталог
`/home/gleb/yi-build-stage2`. Исторические идентификаторы по ELF manifest:
L `5bf43e501be9bddea62b89724c2fa74fd5251f6a4097f8a279a139f1d37ae090`,
D `68c71767326a783c0071beae8f1ad47e1f77efa848c5944bd33b15514cc69f40`.
**Нового вычисления хешей нет**; связь непосредственно прочитанных в этом
проходе файлов с исторической идентичностью опирается на прежнюю проверку.
Адреса — Ghidra ARM, image base `0x10000`, не доказанные runtime-адреса.
Для показанных исполняемых PT_LOAD у L ELF vaddr начинается с нуля, у D —
с `0x10000`; в обоих показанных участках file offset равен Ghidra address
минус `0x10000`. Байты ниже — последовательные **файловые байты в порядке
хранения**, не hex-представление значения ARM-слова. Получены локальным
read-only чтением ELF, без запуска ARM-кода или анализа механизмов защиты.

## Рёбра и условия

Каждая строка — отдельный статический переход; `E/файл:строки` ссылается
на фактический сохранённый экспорт, не на реконструированный псевдокод.
Байтовые якоря вынесены в следующую таблицу, идентификаторы совпадают.

| ID / ребро | Вход, layout и результат | Guards и первичные инструкции |
|---|---|---|
| A. L init → frontend RPC client | `AmbaNetFifo_init` `0x12040`: `clnt_create(host,0x50000001,1,transport)`; полученный client записывается в state `+0x10`. Строки host/transport в исходном доказательстве не разрешены. | `0x12198–0x121b4` выполняется после проверок предыдущей инициализации; нулевой client идёт в error branch. `library-evidence.txt:1441–1453`. Прикладное Create предполагает пригодный state/client, сам null-guard не делает. |
| B. L Create → client stub | `AmbaNetFifo_Create` `0x122b8`: указатель на семь 32-битных слов `+0..+0x18`, копия 28 байт в stack; mutex state `+0x38`; `0x12310` вызывает PLT `0x11c78` → `ipc_netfifo_create_1`, передавая `(config, result, client)`. | `library-evidence.txt:767–775,1587–1651`. После unlock ненулевой статус stub вызывает `clnt_perror`; функция всё равно возвращает stack-result `0x12334`, который на пути ошибки до успешного декодирования **не гарантирован инициализированным**. Нет доказанного sentinel на ошибке. |
| C. L stub → RPC client operation | `0x13278`: клиент, proc `1`, адрес XDR config `0x13360`, config pointer, адрес result XDR `xdr_u_int`, result pointer и два слова timeout из `0x145c8`; непрямой `blx` через `client+4` / ops `+0`. | `library-evidence.txt:3313–3341`, `library-final.txt:3–43`: literals `0x132d0 → 0x13360`, `0x132cc → 0x250ac` — Ghidra external `xdr_u_int`; тело external здесь не исследовано. Возврат операции передаётся caller как status в `r0`; само значение таймаута и поведение транспорта здесь не утверждаются. |
| D. L config XDR | `xdr_IPC_NETFIFO_CFG_s` `0x13360`: семь u32 по `+0,+4,+8,+0xc,+0x10,+0x14,+0x18`; XDR payload **28 байт**, 7 network-order слов. | `library-evidence.txt:3406–3510` и `library-final.txt:43–147`: encode/decode x_op, inline request `0x1c`, `rev` каждого слова; если inline недоступен — 7 последовательных `xdr_u_int`, возврат 0 при первом отказе и 1 при успехе. Семантика полей не выводится из XDR. Длина не включает RPC framing. |
| E. D registration → dispatcher | `main` `0x11210`: `svcudp_create(-1)`, регистрация `(0x50000001,1,dispatcher,0x11)`; literal `0x11304 → 0x11f94`. | `daemon-evidence.txt:934–958`, `daemon-final.txt:3–10`: при нулевом transport регистрация не вызывается; успешность регистрации проверяется. `0x11` — аргумент регистрации, не доказанный фиксированный порт. Никакая доставка не предполагается. |
| F. D dispatcher → decode/handler/reply | `0x11f94` читает procedure из request `+8`; proc 1 выбирает `0x120e4 → 0x11abc`, args `0x120e8 → 0x12128`, result `0x120dc → 0x111d4` (`xdr_u_int` PLT). Stack args zeroed 28 байт; result slot 4 байта. | `daemon-final.txt:11–90,92–144`, `daemon-config.txt:319–325,535–541`. `xp_getargs` false → `svcerr_decode`, handler не вызывается; иначе `blx r7` с args/result/request. Handler return **>0** нужен для `svc_sendreply`; отказ send ведёт в `svcerr_systemerr`. Затем freeargs и freeresult; freeargs failure ведёт к `exit(1)`. Proc 0 и 2 и unknown имеют иные ветви и не являются Create. |
| G. D XDR decode | `0x12128` — серверная config XDR: тот же порядок семи u32 и 28-байтный payload; inline decode с `rev`, fallback `xdr_u_int`. | `daemon-config.txt:535` далее через конец функции `0x122c7`; отдельный экспорт `daemon-evidence.txt:2456–...`. Guard и возвраты как у D; серверный `xdr_u_int` — внешний PLT, а не тело реализации в данном экспорте. |
| H. D handler → AmbaIPC client init | `ipc_netfifo_create_1_svc` `0x11abc` сначала пишет frontend result `0`, при `state+8 == 0` вызывает `RT_NetFifo_init` `0x11604`. Последняя вызывает `ambaipc_clnt_create(1,0x10000004,1)` и сохраняет handle `state+8`. | `daemon-config.txt:325–342,459–472`; `daemon-evidence.txt:1414–1451`; `daemon-config.txt` literals для `0x11658`/`rt_netfifo_prog`. Если create handle не получен, init возвращает `-1`, handler возвращает 1 с result 0. При уже имеющемся handle init возвращает 0 без создания. Имя `RT` не доказывает runtime-соединение. |
| I. D handler → AmbaIPC proc 1 | `ambaipc_clnt_call(handle,1,NULL,0,buffer,0x58,timeout)` на `0x11b28`; `buffer` — локальные 88 байт. | `daemon-config.txt:342–362,459–475`. Успех равен status 0. При ошибке логирование; если handle был создан именно на этом входе (`r6=-1` после успешного init), выход с result 0; если handle существовал при входе (`r6=0`), допускается переход к копированию семи слов и proc 2. Поэтому при ошибке proc 1 оставшиеся байты буфера могут быть неопределены; не заявлять полную инициализацию. |
| J. D handler → AmbaIPC proc 2 | На `0x11b50–0x11b8c` config words копируются на те же offsets `0..0x18` в 88-байтный буфер; `0x11bbc` вызывает `(handle,2,buffer,0x58,&out,4,timeout)`. | `daemon-config.txt:363–405,475–488`. Перед proc 2 повторно проверяется handle, при его отсутствии вызывается init и на ошибке возврат с result 0. При status proc 2 != 0 идёт error branch с result 0; при status 0 4-байтный output копируется в frontend result. Семь скопированных слов — только первые 28 из 88 байт; содержимое/значение остальных 60 и сериализация внутри AmbaIPC неизвестны. |
| K. D handler → frontend reply | `0x11bfc` копирует 4-байтный output proc 2 в result; только затем `SocketSvc_QuerySD(config[3])` и возможный `malloc(0x10)` для локального списка. Handler возвращает `1` и при перечисленных ошибках. Dispatcher кодирует одно unsigned XDR word. | `daemon-config.txt:406–438,488–530`; `daemon-final.txt:40–64,123–130`. QuerySD failure и malloc failure происходят **после** копирования result и не превращают его обратно в 0. Число `1` handler — разрешение reply dispatcher, не значение результата и не гарантия доставки. На внешнем интерфейсе результат не следует отождествлять с входным словом 0. |

## Байтовые якоря рёбер

Каждый hex содержит 16 последовательных байт от указанного адреса;
полные дизассемблированные диапазоны и literal resolutions — в таблице
выше. Повторение меток означает дополнительные anchors для одной строки.
Инструкции little-endian ARM; не следует читать этот hex как одно слово.

| ID | ELF / адрес | Файловые байты |
|---|---|---|
| A | L `0x1219c` | `0120a0e31512a0e300019fe591feffeb` |
| B | L `0x122c0` | `0c4090e5003090e514c090e5041090e5` |
| B | L `0x12304` | `102094e50d10a0e104008de258feffeb` |
| B | L `0x12320` | `000055e30200000a14109fe5100094e5` |
| C | L `0x132a0` | `0110a0e320009fe504508de51c209fe5` |
| C | L `0x132b8` | `005094e535ff2fe114d08de23080bde8` |
| D | L `0x1337c` | `1c10a0e3182093e532ff2fe1000050e3` |
| D | L `0x133ac` | `001094e531cfbfe600c080e504e094e5` |
| D | L `0x13484` | `041084e20500a0e10efaffeb000050e3` |
| E | D `0x11244` | `0900000a1130a0e30120a0e300308de5` |
| F | D `0x11fa8` | `010053e30e00000a0500003a020053e3` |
| F | D `0x11fec` | `f0709fe5e4509fe5ec609fe51c20a0e3` |
| F | D `0x1201c` | `3cff2fe1000050e30200001a0400a0e1` |
| F | D `0x12040` | `37ff2fe1000050e3070000da0d20a0e1` |
| G | D `0x12144` | `1c10a0e3182093e532ff2fe1000050e3` |
| G | D `0x12174` | `001094e531cfbfe600c080e504e094e5` |
| G | D `0x12250` | `0500a0e1defbffeb000050e3c2ffff0a` |
| H | D `0x11ad4` | `006081e5083095e5060053e10500001a` |
| H | D `0x11620` | `30009fe5070090e8d4feffeb000050e3` |
| I | D `0x11b18` | `0110a0e300908de508008de5080095e5` |
| I | D `0x11b28` | `9dfdffeb003050e20600000a4cc19fe5` |
| I | D `0x11b48` | `000056e3e7ffff1a002094e504e094e5` |
| J | D `0x11b50` | `002094e504e094e5083094e518208de5` |
| J | D `0x11b78` | `1ce08de520308de524608de528008de5` |
| J | D `0x11b98` | `04e0a0e314308de204e08de500308de5` |
| J | D `0x11bb0` | `5830a0e3080095e50210a0e378fdffeb` |
| J | D `0x11bbc` | `78fdffeb005050e2b4609fe50b00000a` |
| K | D `0x11bfc` | `14909de5009088e50c0094e501fdffeb` |
| K | D `0x11c74` | `0100a0e374d08de2f083bde8002b0200` |

Последнее слово `0x11c80` в последнем 16-байтном anchor — literal,
не инструкция. Конкретный пример ручной read-only проверки одного anchor
через Python на WSL, без контрольного хеширования:

```bash
python3 - <<'PY'
from pathlib import Path
p = Path('/home/gleb/yi-build-stage2/base-tree/usr/bin/AmbaNetFifoDaemon')
with p.open('rb') as f:
    f.seek(0x11bbc - 0x10000)
    print(f.read(16).hex())
PY
```

Это чтение исходного файла, не повтор запуска Ghidra, анализатора или
целевого кода. Для другой сборки нельзя переносить это преобразование
адреса без самостоятельного чтения её ELF program headers.

## Границы и неизвестное

Не доказаны значения или смысл всех семи полей, инициализация байтов
`0x1c..0x57`, содержимое timeout, формат нижнего AmbaIPC framing, доставка
RPC или работа устройства. Не утверждаются результат вызова внешних
функций на практике, RTOS endpoint, его совместимость и межсистемный
ownership: последнее относится к отдельному IPC-01. У result XDR указан
импорт `xdr_u_int`, а не выдуманная реализация PLT. Структурный 28-байтный
XDR payload не равен полной длине RPC-пакета, а буфер `0x58` не является
доказанным wire layout нижнего транспорта. Анализ касается выбранного
Create, не полного NetFifo/Live и не исследований защит.
