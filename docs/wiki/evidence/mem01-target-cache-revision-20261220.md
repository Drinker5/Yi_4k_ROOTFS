# MEM-01: ограниченная проверка target Cache ID и sync guards

**Вердикт: PL310 r3p0 не установлен; MEM-01 PARTIAL.** В перечисленных
выбранных телах не найдено чтение `C+0` как Cache ID и сравнения revision,
управляющего выбранной записью sync. Это не утверждение обо всём образе:
динамические callback targets, conversion и другие вызываемые функции не
исчерпывались, runtime identity/integration не наблюдались.

## Идентичность и метод

Marked RTOS `yi-localbusy-v2-2749r-marked.a9s`, SHA-256
`38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`,
runtime mapping `a0100000..a0824f67`, metadata imageBase 0. SHA повторно
не вычислялся: использована ранее аудированная идентичность в первичных
экспортах. File offset = VA − `a0100000`. Значения ячеек в файле — не
наблюдение runtime. Первичные экспорты и конечная byte-проверка указаны в
`F:\TEMP\opencode\yi-preserved-20261219\mem01-target-cache-revision-20261220\manifest.txt`;
`check_bytes.py`, `checks.log`, `exit.txt`: 28/28 совпадений, exit 0.
Сопоставление bytes автоматическое; интерпретация инструкций/guards ручная.

## Выбранные функции и reads

| Тело / первичный экспорт | Что действительно читается и какова граница |
|---|---|
| `a04a28f8..a04a298f`, `outer-controller-init.txt:3–69` | `a04a2908` (`004093e5`, offset `3a2908`) читает **ячейку** `[a062db80]` в `r4`, не `C+0`. Далее reads `C+f60`, `C+104`, `C+77c`; `a04a2938` `043194e5` — `C+104`, не Cache ID. В теле нет read `C+0`; вызов `a04a1e7c` рассмотрен отдельно. |
| `a04a1e7c..a04a1ee3`, `outer-init-candidates.txt:73–126` | `a04a1e90` `003093e5` читает глобальный callback `[a078c0ec]`, не `C+0`; после успешного callback загружается `C=[a062db80]`, читается `C+77c` на `a04a1eb4` `7c2793e5`. Нет read `C+0` в этом теле. Callback — косвенный вызов; все возможные runtime targets не охвачены. |
| `a04986e0..a0498727`, `outer-init-candidates.txt:3–36` | Writer записывает callback targets: `a049870c` `00c081e5` → `[a078c0ec]=a04986b0`, `a0498710` `002083e5` → `[a078c0f0]=a0498684`, затем вызывает `a03bc458`. В этом writer нет read `C+0` или revision guard; результат вызова не отменяет предшествующие записи. Динамическое выполнение writer не подтверждено. |
| `a04987f0..a0498853`, `a04a2568..a04a283b`, `rtos-export.txt:1645–1971` | `a04a2588` `002093e5` читает глобальную ячейку C, `a04a2594` `002192e5` — `C+100`. Загрузки из callback cells не являются read `C+0`; CP15 cache operations не являются идентификацией внешнего контроллера. В показанном wrapper нет read `C+0`/revision compare. Callees `a04a40fc`, `a04a3b24` и косвенные callbacks не приравнены к инлайн-телу и не переисследованы. |

`outer-cache-cells.json:20–28`: initial `[a062db80]` (file offset
`52db80`) raw `002000f0` → `C=0xf0002000`, если значение сохранилось.
Таким образом, при сохранности C selected sync address `f0002730`.
`outer-callbacks.txt:3–29` описывает первоначальные no-op targets, но
после writer targets другие; их динамический выбор и успех неизвестны.

## Guards до записей 1 в `C+730`

Для диапазона ниже предполагается обычная не переполняющаяся арифметика.
Входы wrapper: A, N; выход — void. Первичный
`rtos-export.txt:1662–1762,1791–1971`:

| Ветвь / VA / bytes (offset = VA−a0100000) | Условия и альтернативы |
|---|---|
| Общий вход | `a04a2568` `000051e3` и `a04a256c` `1eff2f01`: N=0 → return. Иначе `start=A&~31`, `end=A+N−1`. `a04a2594` `002192e5`, `a04a259c` `9000000a`: если всё слово `[C+100]==0`, L1-ветвь и return без выбранного outer sync; иначе page/tail. Предварительный alignment diagnostic при `(A&31)!=0` и глобальном flag не является revision test. |
| Intermediate `a04a2690` `300789e5`, offset `3a2690` | До конца страницы меньше end (`a04a25ac` `4700009a` иначе tail); `a04a40fc(start)==0` (`a04a25cc` `3300001a`, иначе L1 continuation); после двух `a04a3b24` entry callback должен вернуть 0 (`a04a261c` `1f00001a`, иначе L1 continuation). PA-цикл batches ≤`0x200` со stores `+7f0`, exit/entry callbacks; их последующие returns не проверяются. После цикла `+730=1`, exit callback, DSB/L1. Если PA start > end, `a04a2624` `7800008a` ведёт через `a04a280c` прямо к sync после загрузки C — наличие хотя бы одной `+7f0` записи не является обязательным guard. |
| Tail `a04a27ac` `301788e5`, offset `3a27ac` | Для оставшегося участка `a04a40fc(start)==0` (`a04a26dc` `3600001a`) и entry callback return 0 (`a04a2734` `2000001a`); иначе L1 continuation. Те же conversion, batches и callbacks; если PA start > end, `a04a273c` `3800008a` через `a04a2824` переходит к sync без обязательной `+7f0` записи. Затем exit callback, DSB/L1, return. |
| Init helper `a04a1ecc` `301783e5`, offset `3a1ecc` | Entry callback return 0 (`a04a1e9c` `0e00001a`); иначе return без записи helper. Затем `C+77c=ffff`, чтение `a04a1eb4` `7c2793e5` до нуля, ветвь `a04a1ebc` `fcffff1a`; потом sync=1 и exit callback. |
| Controller init `a04a2984` `303784e5`, offset `3a2984` | После вызова helper и конфигурационных stores `C+77c=ffff`, чтение `a04a2974` `7c3794e5` до нуля, `a04a297c` `fcffff1a` повторяет цикл; затем sync=1, `C+100=1`, return. Успех helper не проверяется; выполнение init не установлено. |

В выбранном region predicate результат 0 обусловлен существующей записью
`attributes=0x1060d`, при условии её инициализации и сохранности;
см. [outer-cache evidence](mem01-outer-cache-20261219.md#точный-predicate-для-outer-branch).
Callback success и возвращение вызываемых функций — runtime условия, не
предполагаемые гарантии; вызовы и значение C могут меняться.

## Сопоставление условия r3p0

| Условие | Target evidence |
|---|---|
| PL310 r3p0 | Проверенного silicon Cache ID/revision или integration в выбранных evidence нет; численного формата revision и сопоставления нет. Сходство offsets не идентифицирует контроллер. |
| `0x730` против `0x740` | Показанные RTOS записи используют `+730` со значением 1; revision-dependent выбор `+740` в перечисленных телах не показан. Это не свидетельство target Linux CONFIG. |
| Эффект erratum | [Уже прочитанный Kconfig help](mem01-pl310-753970-help-20261220.md#полный-блок-help): при некоторых условиях эффект на store buffer сохраняется **после завершения** cache sync и препятствует слиянию последующих writes; workaround заменяет `730` на `740`. Применимость к target неизвестна. |

Отсутствие polling `+730` не доказывает отсутствия hardware completion;
отсутствие показанного workaround не доказывает незавершение, дефект
coherency или timeout. Linux v3.10.71 и наличие upstream CONFIG не
устанавливают target config; RTOS не Linux. Условные mapping attributes
[cachemap](mem01-cachemap-20261219.md) не закрывают общий contract.
Полный ownership, retention/reuse и coherency остаются открыты;
[матрица](firmware-plan-final-audit-20261220.md#матрица): 16 DONE / 20,
3 PARTIAL, 1 OPEN. Устройство и выполнение образа не использовались.
