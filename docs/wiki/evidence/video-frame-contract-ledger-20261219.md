# RTOS-03: ledger записей VideoEnc → FIFO → UVC sender

**Авторский вердикт: COMPLETE_PENDING_FINAL_VERIFICATION** для выбранного
условного статического тракта по
[буквальному критерию RTOS-03](../../firmware-analysis-plan.md): у
заявленных ниже рёбер приведены producer, consumer, поля, условия и
первичные байты; непрослеженные связи явно вынесены за границу. Это не
независимое итоговое подтверждение, не доказательство runtime-кадра и не
изменение плана. Внешний DSP producer, общая Linux-память и её ownership
в этот контракт не включаются.

## Идентичность и первичные источники

Выбран exact **marked 2749r**, не stock:
`38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`,
ARM LE, raw mapped `a0100000–a0824f67`. Это идентичность из прежней
[frame-queue](../frame-queue.md) и текущих метаданных Ghidra MCP;
повторного хеширования не выполнялось. File offset для этого mapping —
адрес минус `0xa0100000`. Указанные глобальные RAM-объекты не были
прочитаны на работающей камере.

Один выбранный headless read-only экспорт `E`:
`F:\TEMP\opencode\yi-preserved-20261219\rtos03-frame-ledger-20261219\frame-export.txt`,
скрипт `FrameLedgerExport.java`, `console.log`, `headless.log`, `script.log`
рядом. `-process yi-localbusy-v2-2749r-marked.a9s -readOnly -noanalysis`
в отдельном `Z:\opencode\storage-dcf-search-20261219\DcfIsolated`,
exit 0; изменения проекта отброшены. В **этом** изолированном проекте
запрошенные обычные функции оказались `null` (`E:3–25`): это не успешный
экспорт их тел. Два неоформленных участка `a046ca94` и `a0233434`
получены там `PseudoDisassembler` (`E:27–149`), без сохранения функций.
Jump-table words `a046cab0–a046cae0` — данные, хотя pseudo-disassembler
выводит для них мнемоники.

Для обычных функций использованы read-only ответы Ghidra MCP **другой,
уже открытой базы того же отмеченного raw**, предварительно подтверждённой
`get_program_info`: `disassemble_function` / `decompile_function_by_address`.
Их ключевые первичные инструкции с байтами сохранены ниже, а переданные
ранее полные условия — в [frame-queue](../frame-queue.md),
[encoder-control](../encoder-control.md) и
[USB submit evidence](usb-submit-20261219.md). MCP `a044f05c` вернул
`FUNCTION_NOT_FOUND`; dispatcher ниже опирается на ранее сохранённые raw,
а не на выдуманное тело этой функции.

## Словарь форматов — не взаимозаменяемы

| Объект | Формат и измеренные поля |
|---|---|
| VideoEnc input | `input+0x04` stream index, `+0x18` адрес `A`, `+0x1c` байт типа, `+0x24` размер `N`. Семантика прочих полей не выводится здесь. |
| FIFO descriptor `D` | `0x20` байт / восемь 32-битных слов; в выбранной ветви `D+0x14=A`, `D+0x18=N`, `D+0x10` — байтовый type, `D+0x1c` переносится writer и sync, но назначение в UVC callback не установлено. Спецразмер **`0x00ffffff`** — sentinel, не `0xff000000`. |
| FIFO task message `T` | выбранный `0x04000002`: `T+0` event, `T+4` object `O`, `T+8..+0x27` — копия восьми слов `D`; размер описанного содержимого `0x28`, размер backing queue здесь не переоценивается. Это не UVC frame queue. |
| UVC queue entry `Q` | `0x14` байт / пять u32: `Q+0=A`, `Q+4=[a142fa14]` (второй источник при wrap), `Q+8=[a142fb48]` (граница), `Q+0x0c=N`, `Q+0x10=0` в выбранном callback. Именно **`+0x0c`**, не `+0x18`, содержит размер в Q. |
| USB buffer | отдельный staging buffer `*a142fb74`: 2-байтный заголовок, затем копия `N` байт; нижний USB request и его descriptor нельзя отождествлять с D или Q. |

## Whole-edge ledger

Условие «запись доступна» — предпосылка статического контракта, не
runtime evidence. `E` ниже означает упомянутый сохранённый headless
файл; остальные raw anchors — текущие read-only MCP ответы или уже
сохранённые в `frame-queue.md`.

| Ребро producer → consumer | Поля, точные инструкции/байты | Guards / граница |
|---|---|---|
| **Регистрация VideoEnc → callback** | `a0460ec4` регистрирует `a0460754` для событий 4/5: `a046101c 541700e3`, `a0461028 6080f9eb → a02c11b0`, `a046102c 541700e3`, `a0461038 5c80f9eb → a02c11b0`. При выбранном create `a04703a0 942a0ce3` и `a04703b0 85c3ffeb → a04611cc` регистрируют `a046ca94` в пустом bits-manager slot. `a0460754` использует индекс `input[1]`; `a04608f0 1f10a0e3 mov r1,#0x1f`, `a04608f8 33ff2fe1 blx r3`. [Frame queue](../frame-queue.md#обычный-videoenc-producer-и-primary-identifier). | Это условные регистрации/dispatch; внешний DSP → исходный input и его фактическая доставка за границей. Строковые имена не заменяют writer/reader аргументов следующей строки. |
| **VideoEnc callback → D → FIFO WriteEntry** | При event, выбирающем участок `a046cae4`: `a046cae4 241092e5 ldr r1,[r2,#0x24]`, `a046cb10 28108de5 str r1,[sp,#0x28]` = `D+0x18`; `a046cb68 182094e5 ldr r2,[r4,#0x18]`, `a046cb78 24208de5 str r2,[sp,#0x24]` = `D+0x14`; `a046cb70 10108de2 add r1,sp,#0x10`, `a046cb7c b495ffeb bl a0452254`. Тип input `+0x1c` записывается байтом `D+0x10` на `a046cb2c/38`. `E:48–86`. | `a046ca94` вычитает `0x16` из event, делает bounded jump-table; именно event `0x1f` попадает в слот по `a046cad4 → a046cae4`. `N==0x00ffffff` идёт в отдельную ветвь `a046cb20`, не в обычное построение адреса. Вход и handle должны быть корректными; не утверждается реальная регистрация/доставка. |
| **Primary base ↔ UVC virtual identity** | Base `a046fecc`: `a04701e8 10208de5 str r2,[sp,#0x10]` с `r2=0` → config `+8`; `a04701ec 08408de5 str r4,[sp,#8]` → config `+0`; `a0470204 f481ffeb bl a04509dc`. UVC `a0233508`: `a023359c 00e094e5 ldr lr,[r4]`, `a02335b8 00e08de5 str lr,[sp]`, `a02335bc 0c308de5 str r3,[sp,#0xc]`, `a02335c0 04108de9 stmib sp,{r2,r12}`, `a02335c4 047508eb bl a04509dc`; `r3=a0233434`, `r12=1`. | При успешном primary create, сохранности `[a13c82d8]` и успешном UVC create используется один encoder identifier, **не один FIFO handle**. Base выбирается по identifier; register callback сохраняется в `H+0xa4` (`a0450bcc/a0450bd0`, [источник](../frame-queue.md#peek-entry--локальное-сообщение)). Фактическое содержимое RAM не наблюдалось. |
| **D → base FIFO slot** | `a0452254`: writer читает D words и пишет slot по индексу шага `0x20`: `a04523c0 802281e7`, `a04523e0 143095e5`, `a04523f4 143088e5`, `a04523d8 18e095e5`, `a04523e8 18e088e5`, `a04523e4 1cc095e5`, `a04523fc 1cc088e5`. | `O=[handle+4]`, активное поле `O+0xc`, ненулевой D, проверки заполнения и locks; иначе функция может вернуть ошибку без заявленной передачи. Скопированы восемь слов, а не payload N байт. |
| **Base FIFO → FIFO task queue** | Если `O+0x10==0`, `a045277c 8173a0e3 mov r7,#0x4000002`, `a0452788 04609ae5 ldr r6,[r10,#4]`, `a045278c 68708de5 str r7,[sp,#0x68]`, `a04527a4 6c608de5 str r6,[sp,#0x6c]`; `a0452790/27a8 0f00aee8` копируют D двумя блоками по 16 байт; `a04527b8 76a7fdeb → a03bc598`, очередь `a19662bc`. | При ошибке send есть логирование; достижение reader не доказано. Альтернативный `O+0x10!=0` вызывает `a044e8d4` непосредственно на `a0452464 1af1ffeb`, это другая ветвь, не та же очередь. `r4=[r10+4]` на входе writer — совпадение object при сохранности handle. |
| **FIFO task queue → SyncWritten** | Сохранённые raw: `a044f0bc 2ab5fdeb → a03bc56c`; `a044f0c0 40309de5 ldr r3,[sp,#0x40]`; `a044f0c4 810353e3 cmp r3,#0x04000002`; `a044f0c8 3701000a beq a044f5ac`; `a044f5ac 44009de5 ldr r0,[sp,#0x44]`; `a044f5b0 48108de2 add r1,sp,#0x48`; `a044f5b4 c6fcffeb → a044e8d4`. | При успешном dequeue event, O и копия D попадают в SyncWritten; поле `O+0x10` повторно читается и для нижеописанного обхода должно оставаться 0. Исходный сохранённый raw — [dispatcher](../frame-queue.md#уточнение-identity-и-закрытие-dispatcher-ребра); новая функция dispatcher в изолированном проекте не создана. |
| **SyncWritten → virtual slot → callback** | `a044e8d4` при `O+0x10==0` выбирает активный virtual FIFO с равным identifier `+8`, `+0xc4==0`, копирует все восемь слов в slot с шагом `0x20`. Для ordinary entry: `a044ee44 3be002fa → a0506f38`, `a044ee48 033092e1 orrs r3,r2,r3`, `a044ee50 7f00001a bne`; `a044ee58 a4309ae5 ldr r3,[r10,#0xa4]`, `a044ee60 8affff0a beq`; `a044ee68 8143a0e3 mov r4,#0x4000002`, `a044ee90 0820a0e1`, `a044ee94 0410a0e1`, `a044ee98 a4309ae5`, `a044eea0 33ff2fe1 blx r3`. | Требуются совпадающий identifier, живой slot, `D+0x18 != 0x00ffffff`, type byte `!=0xff`, нулевой результат показанной проверки и ненулевой callback. Target равен `a0233434` только при сохранности установленного поля; отдельные sentinel/full события не называются обычным кадром. |
| **UVC callback → Peek D** | `a023343c 810351e3 cmp r1,#0x4000002`; `a0233468 0c108de2 add r1,sp,#0xc`; `a023346c 0020a0e3 mov r2,#0`; `a0233470 3a7908eb bl a0451960`. Peek `a0451a80 809094e5 ldr r9,[r4,#0x80]`, `a0451a98 82c289e0 add r12,r9,r2,lsl #5`, `a0451aa4 00c086e5 str r12,[r6]`. | Peek должен успешно предоставить указатель D. **Сам callback не проверяет return Peek непосредственно:** после call он сравнивает handle с `[a142fb60]` (`E:112–117`); поэтому успешность Peek — явная предпосылка интерпретации D, не наблюдённый guard. Несовпадение handle или выключенный `[a142fb50]` ведут к Remove, не к публикации Q. |
| **Peek D → UVC Q** | `a02334bc ff24e0e3 mvn r2,#0xff000000` = `0x00ffffff`; `a02334c0 181093e5 ldr r1,[r3,#0x18]`; `a02334cc 1020d3e5 ldrb r2,[r3,#0x10]`; `a02334d0 012042e2 sub r2,r2,#1`; `a02334d4 020052e3 cmp r2,#2`; `a02334d8 eaffff8a bhi` reject; `a02334f0 140093e5 ldr r0,[r3,#0x14]`; `a0233500 b3ffffeb → a02333d4`. `E:125–149`. | Нужны совпавший handle и активный sender; `N!=0x00ffffff`, type ∈ {1,2,3}. `r2=[a142fa14]`, `r3=[a142fb48]`, пятый аргумент 0. Не отождествлять D с Q. |
| **Q producer → UVC queue → sender** | `a02333e0 04008de5 str r0,[sp,#4]`; `a02333e8 08208de5 str r2,[sp,#8]`; `a02333fc 0c308de5 str r3,[sp,#0xc]`; `a02333f0 10108de5 str r1,[sp,#0x10]`; `a0233400 14c08de5 str r12,[sp,#0x14]`; `a0233404 632406eb → a03bc598`. Queue init `a02337b4 1420a0e3` size `0x14`, `a02337b8 8030a0e3` count `0x80`, `a02337bc 5c2306eb → a03bc534`. Sender `a0232f0c 14108de2` Q=`sp+0x14`, `a0232f28 8f2506eb → a03bc56c`, `a0232f38 20a09de5 ldr r10,[sp,#0x20]` = Q `+0x0c`. | Одна и та же queue `a142fa30`; enqueue неноль только логирует ошибку, а успешный dequeue требует return 0. Параметр `3000` передан обоим вызовам, единицы не установлены. Producer не доказывает delivery и не превращает отдельные Q/D в один формат. |
| **Sender Q → копия → USB submit** | После dequeue `a0232f58 14209de5` читает Q `+0`, `a0232f6c 1cc09de5` — Q `+8`, `a0232f64 01065ae3 cmp r10,#0x100000`; `a0232f80 0a3082e0 add r3,r2,r10`, `a0232f84 03005ce1 cmp r12,r3`. Wrap: `a0232fb8 b0a501eb`, `a0232fcc aba501eb → a029c680`; без wrap — `a0233144 → a029c680`. `a0232fd4 02108ae2 add r1,r10,#2`, `a0232fd8 6420a0e3 mov r2,#0x64`, `a0232fe0 180c0aeb → a04b6048`; `a0232ff4 267b08eb → a0451c94(handle,1)`. | `[a142fb50]!=0`, `a04b2e58()!=0`, `[a142fb74]!=0`, `[a142fb68]!=0`, format `!=6`, dequeue 0. При `N<=0x100000` копируется в buffer `+2` одна или две части; при большем N submit пропущен, Remove остаётся. Нижний USB return игнорируется; аппаратный completion/host delivery не доказаны. |

### Уточнение расхождения USB timeout

[Прежний отчёт USB submit](usb-submit-20261219.md#caller-и-аргументы)
называет третий аргумент `0x100`, однако именно в текущем чтении exact
`a0232fd8` байты `6420a0e3` дизассемблируются как `mov r2,#0x64`
**(100 десятичных)**. Аналогичные `a02330dc` и `a0233124` также читаются
как `mov r2,#0x64`. Здесь сохранено наблюдение инструкций, без изменения
чужого свидетельства и без вывода о единицах таймаута; противоречие должно
быть передано автору USB evidence.

## Явно непрослеженное

* DSP/hardware producer исходного input, фактическое исполнение callback,
  наличие живых FIFO и runtime identity не доказаны; event registration —
  статический контракт при соблюдении условий.
* Результат публикации на каждой очереди не гарантирует доставку до
  последующего reader; для `Peek` отмечена отдельная предпосылка успеха.
* `Q+4/+8` и обработка wrap описываются как прочитанные границы и адреса,
  без заявления физического backing, ownership, lifetime или синхронизации
  RTOS ↔ Linux: это отдельный MEM-01.
* Нижний USB request, аппаратное завершение, актуальный формат кадра и
  декодирование не следуют из выбранного submit. Start/command `0x49`,
  полный DSP interface и другие тракты вне RTOS-03.
