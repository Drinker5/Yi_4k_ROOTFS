# RTOS-03: итоговая проверка выбранного тракта, 2026-12-20

**Вердикт: PASS** по буквальному статическому критерию для 11 рёбер
[ledger](video-frame-contract-ledger-20261219.md). Это не доказательство
исполнения или доставки кадра. Форматы и условия ниже относятся только к
выбранным ветвям.

Повторно прочитан exact marked
`F:\TEMP\opencode\yi-preserved-20261219\yi-localbusy-v2-2749r-marked.a9s`:
7 491 432 байта, SHA-256
`38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`.
Raw mapping `a0100000..a0824f67`; в таблице file offset равен VA −
`a0100000`, а metadata imageBase 0 не используется как база offsets.
Experimental-образ не использовался.

Проверка полей, dataflow и guards в таблице — **ручная** по существующим
экспортам и дизассемблированию; проверка соответствия байтов — отдельно
автоматическая. `E` — сохранённый
`rtos03-frame-ledger-20261219/frame-export.txt`, `O` — существующий
`storage-dcf-search-20261219-180113/objdump-a32.txt`; оба расположены в
`F:\TEMP\opencode\yi-preserved-20261219\`. Для обычных функций, отсутствующих
в `E`, использованы также существующие полные exports, указанные ниже и в
`edges.json`. Jump table `a046cab0–a046cae0` — данные, не инструкции.

| № и producer → consumer | Поля, условия и результат; первичные VA / file offset и примеры raw | Вердикт |
|---|---|---|
| 1. Регистрация VideoEnc → callback | `a0460ec4` регистрирует `a0460754` на события 4/5: `a046101c–a0461038` / `0036101c–00361038`, включая `6080f9eb`, `5c80f9eb`. Создание передаёт `a046ca94` в `a04611cc`, который проверяет пустой slot (`a04611e8–a0461204` / `003611e8–00361204`). `a0460754` использует индекс input и передаёт event `0x1f` и input через callback: `a04608e8–a04608f8`, `1f10a0e3`, `33ff2fe1`. Условные регистрации, не наблюдение события. O; `mem01-completion-20261219/rtos-export.txt`, `rtos-export-v2.txt`. | PASS |
| 2. Callback → D → WriteEntry | Event `0x1f` выбирает `a046cae4` через table word `a046cad4=e4ca46a0`. D — восемь слов: `input+0x24→D+0x18` (`241092e5`, `28108de5`), `input+0x18→D+0x14` (`182094e5`, `24208de5`), младший байт `input+0x1c→D+0x10`; `a046cb7c b495ffeb` вызывает `a0452254`. Sentinel `N=0x00ffffff` идёт отдельно. VA `a046ca94–a046cb7c`, offset `0036ca94–0036cb7c`; E:27–86. | PASS |
| 3. Primary base ↔ UVC virtual identity | Base config `+0=encoder object`, `+8=0`: `a04701b4–a0470204` / `003701b4–00370204`, включая `10208de5`, `08408de5`, `f481ffeb`. UVC config `+0=[a13c82d8]`, `+8=1`, `+0xc=a0233434`: `a023357c–a02335c4` / `0013357c–001335c4`; `a0450bcc 0c3097e5`, `a0450bd0 a43084e5` сохраняют callback в `+0xa4`. При успешном primary create и сохранности output identifier совпадает, handles различны. O; `mem01-completion-20261219/rtos-export-v8.txt` (`a021d274`), `rtos-export-v3.txt` (`a03d2858`, `a046fecc`), `ipc01-fifo-constructor-20261219/constructor-export.txt`. | PASS |
| 4. D → base FIFO slot | `a0452254` берёт `O=[handle+4]`, проверяет активность, D, заполнение и locks; `a04523a4–a04523fc` / `003523a4–003523fc` копирует восемь слов в slot с шагом `0x20`, включая `+0x14/+0x18/+0x1c` (`802281e7`, `143095e5`, `143088e5`, `18e095e5`, `18e088e5`). Ошибка может прервать путь; payload не копируется. O; `mem01-shared-payload-20261219/rtos-export.txt`, функция `a0452254`. | PASS |
| 5. Base FIFO → task queue | При `O+0x10==0` формируется T: event `0x04000002`, O и восемь слов D на `T+8..+0x27`; `a045277c–a04527b8` / `0035277c–003527b8`: `8173a0e3`, `04609ae5`, `68708de5`, `6c608de5`, `76a7fdeb` → send в `a19662bc`. Ошибка send логируется. При ненулевом `O+0x10` отдельная прямая ветвь `a0452464 1af1ffeb → a044e8d4`. O; полный writer export из строки 4. | PASS |
| 6. Task queue → SyncWritten | При предоставлении dequeue сообщения event `0x04000002` dispatcher `a044f0bc–a044f0c8` / `0034f0bc–0034f0c8` содержит `2ab5fdeb`, `810353e3`, `3701000a`; `a044f5ac–a044f5b4` / `0034f5ac–0034f5b4` передаёт O из `sp+0x44` и D из `sp+0x48` в `a044e8d4` (`44009de5`, `48108de2`, `c6fcffeb`). Успешный dequeue — предпосылка, не заявленная проверка return dispatcher. O; `mem01-completion-20261219/rtos-export-v2.txt`, `a044f05c`. | PASS |
| 7. SyncWritten → virtual slot → callback | При повторно нулевом `O+0x10` выбираются активный virtual с равным identifier `+8`, `+0xc4=0` и имеющимся slot; восемь слов копируются с шагом `0x20`: `a044e958–a044e960`, `a044ec20–a044ed5c`, `a044ef48–a044ef70` / offsets `0034e958`, `0034ec20`, `0034ef48`. Обычный callback требует `D+0x18!=0x00ffffff`, type byte `!=0xff`, нулевой результат проверки и ненулевой callback: `a044ee20–a044eea0`, включая `3be002fa`, `033092e1`, `7f00001a`, `a4309ae5`, `33ff2fe1`. Target `a0233434` условен сохранностью регистрации. O. | PASS |
| 8. UVC callback → Peek D | `a023343c–a0233470` / `0013343c–00133470`: event `0x04000002`, вызов Peek `3a7908eb`; `a0451a80–a0451aa4` / `00351a80–00351aa4` возвращает указатель на slot `base+index*0x20` (`809094e5`, `82c289e0`, `00c086e5`). Успешный Peek — предпосылка: callback непосредственно не проверяет его return, а сравнивает handle с `[a142fb60]`. Несовпадение или выключенный sender ведёт к Remove. E:96–129; O. | PASS |
| 9. Peek D → аргументы UVC Q | При совпавшем handle, активном sender и успешном Peek `a02334b8–a0233500` / `001334b8–00133500` отвергает N `0x00ffffff` и type вне 1–3 (`ff24e0e3`, `181093e5`, `1020d3e5`, `012042e2`, `020052e3`, `eaffff8a`); передаёт `A=D+0x14`, N, `[a142fa14]`, `[a142fb48]`, 0 в `a02333d4` (`140093e5`, `b3ffffeb`). E:125–149. | PASS |
| 10. Q producer → очередь → sender | `a02333d4–a0233404` / `001333d4–00133404` собирает Q: `+0=A`, `+4=второй источник`, `+8=граница`, `+0xc=N`, `+0x10=0`, send `632406eb`. Очередь `a142fa30`: `a02337b4 1420a0e3` — элемент `0x14`, `a02337b8 8030a0e3` — `0x80` элементов. `a0232f28 8f2506eb` — dequeue; при return 0 `a0232f38 20a09de5` читает Q `+0xc`. Send error логируется; единицы аргумента 3000 неизвестны. O. | PASS |
| 11. Sender Q → copy → USB submit | При активном sender, готовности и ненулевых буферах, format `!=6` и успешном dequeue, `a0232f58–a0232fcc` / `00132f58–00132fcc` проверяет `N<=0x100000` и копирует одну или две части в staging buffer `+2`; без wrap — `a0233138–a0233148` / `00133138–00133148`. `a0232fd4 02108ae2` задаёт `N+2`, `a0232fd8 6420a0e3` — `r2=0x64` (**100 десятичных**), `a0232fe0 180c0aeb` вызывает submit, `a0232ff4 267b08eb` — Remove. При большем N submit пропущен, Remove остаётся; return submit игнорируется. O. | PASS |

## Автоматические проверки и границы

Скрипт проверил 90 явно записанных в ledger anchors, все 120 слов двух
pseudo-ranges E, 14 явно указанных относительных branch targets и 991 строку
выбранных диапазонов O на совпадение с raw; ошибок нет, exit **0**. Это
проверка байтов и адресов, не автоматическая проверка семантики или guards.
Первый пробный запуск ошибочно ожидал 12 строк вместо фактических 11 и
завершился exit 1; журнал сохранён как `run-initial-count-error.log`.

Скрипт `verify.py`, `commands.txt`, `edges.json`, `checks.json`,
`anchors.json`, `pseudo.json`, `branches.json`, `instructions.csv`,
`result.json`, `run.log`, `exit-code.txt`:
`F:\TEMP\opencode\yi-preserved-20261219\rtos03-final-verification-20261220\`.
У каждой строки CSV сохранены VA, file offset, raw и текст существующего
export; `edges.json` содержит отдельный вердикт по каждому ребру.

Не прослежены и не предполагаются DSP producer входа, runtime identity,
фактическая успешность Peek/доставки по очередям, ownership и удержание
payload, полная coherency, USB completion и приём host. Число `0x64`
исправляет прежнее значение `0x100`; единицы таймаута не установлены.
План и другие документы этим отчётом не изменяются.
