## 13. Сеансовый выбор Webcam: UX и mock сравнения

Владелец хочет штатно загрузить камеру, выбрать Webcam в меню без USB,
затем подключить кабель; live switch Files→UVC и полный холодный boot не
критерии. «Настройки → USB → Веб-камера» только предложено, не реализовано.
Независимый verifier запустил `compare.py` на стенде `a87335c`, Unicorn 2.1.4:
код 0. Обычный post-boot fixture сравнил stored USBMode 0/3 без подмены
чтения, общий bootstrap до attach, свежий CONNECT через `0xa0192550`;
`ClassHook(1)`/`(9)` дали ровно один соответствующий вход backend. Стоп —
до backend; I/O mock, не меню, USB video или оборудование.

`irungentoo/yi-hack` `75af5a6` использован только как внешний источник
распаковки и логов 1.10.9; исходников USB UI/attach там не подтверждено,
лицензия не подтверждена, код не копировали.

Независимая совместная эмуляция: verifier пересобрал точные `usb-choice.c/.h`
в GCC 13.2 `-Werror` DLL (код 0); `integration.py` вместе с compare и
`test-usb-handoff` завершился кодом 0, хеши RTOS/Linux проверены. Без выбора —
единственный MSC entry; synthetic select=1 сам ничего не запускает, следующий
attach=2 выбирает UVC, а при активном Files — select=0. SetupPref и сектор
не изменились. Модельные строка/UI ready/idle и scoped read; стоп до backend.
Статика показывает общую очередь lock-screen GUI/CONNECT; новая команда ещё
не подключена, очередные гонки — отдельная незавершённая проверка. Нет видимого
пункта, полной сериализации или доказанного USB-видеопотока на штатном железе.

Два временных независимых опыта: `fifo.py` — 3/3, код 0 (menu→CONNECT:
только UVC; CONNECT→menu: только Files и reject; failed enqueue сохраняет
логический Files, raw index становится 3). `ui_ack.py` — 4/4, код 0; точная
DLL GCC 13.2 `-Werror` — код 0. Модель ACK: raw `1→1→3`; при fail/REJECT/stale
остаётся `1`, SetupPref неизменён; без ACK-записи отрицательный контроль дал
assertion, код 1. Очередь/sentinel/seam/ACK/экран — не native; стек не прошит.

Независимо декодирован офлайн-срез ROMFS (CRC32 `53f50d51`, `0x34c` entries,
Python code 0): `0x16a` — `USB: Mass storage`, `0x170` — `USB: USB UVC`.
Статическая запись RTOS `0xa06af544`: `+4=0x170`, `+0x10=3`.
Bounded Unicorn штатного initializer `0xa017c868`, code 0, count 4: getter
`0→0x16a`, `3→0x170`; точный getter независимо не проверен. Rendering и вход
из обычного UI не установлены. Статика: normal candidate screen передаёт ID
GUI API; штатный setter позднее сохраняет (`0xa017be24`) и без session-only
адаптации не подходит. Это не видимый экран, физический UVC или готовая прошивка.

Независимый `type4_test.py`: code 0, синтетика 520×120, runs 1/256;
проверены row-overrun, truncation и tail, условные индексы. SHA RLE-синтетики
`c2173085…a1069b`. Тот же декодер штатной записи `0x319` дал 62 400 indices,
полный SHA-256 `68126f5b81f3818de7322c3998d40d5fe1e7693c60014bbd5e8bdaae4324ff84`;
прежняя ошибка суффикса была опиской. ARM stock parser с CRC-проверенным
`bitmaps_us` и mock I/O ранее завершился code 0: owner count `0x607`,
`0x319` W520 H120. Type4 caption pathway/stride статически проверены,
runtime — нет. Текущие locale, palette/CLUT, цвет, render, click/hitbox и
свободный slot не доказаны; новый ресурс только в temp, не в FW и не на камере.

Статика текущей ветки: штатный RTOS UVC Commit проходит AppHandler/REC к
флагу и регистрации кадрового callback. Нужное событие `0x10010001` найдено
при штатном LIVEVIEW или остановке netfifo; периодичность/повтор после Commit
на уже работающем preview и сами видеокадры не доказаны.

Linux fallback: `nm -u` у `g_serial/g_ether` показывает импорты composite API,
не полный набор нативных экспортов/ABI. `vermagic` и Debian 6.1 (5/5)
недостаточны; нужны целевые Kbuild/Module.symvers и доказанный local frame
source. Fallback не выбирался; передача и реальная камера не проверялись.

**Уточнение type4 RLE:** прежняя синтетика была несовместима со stock draw
(7-bit run mask; 42 944 вместо 62 400). Независимо проверена conservative
серия с runs ≤128 и без MSB: маска 62 400, SHA RLE
`2c50fb02…aea7671`, RAW `a575808d…255fe`. Verifier заново собрал DLL и
исполнил `ram_probe.py` (код 0); stock parser/ARM draw вернули 0. Контрольная
штатная запись цела; опытная 520×120, stride 536, совпала с маской: фон 0
сохранён, 1 записан, canaries intact. Выход SHA-256
`64edb93a4b3208645410e1877474e77d5b2d30990ed1dbf8a0b6181af6f64e2c`.
Неверный expected-фон дал assertion (1). Отдельная временная bitmap и mock
file I/O — не штатные compositor/палитра/click/UI/camera.

Новый исходный модуль рабочего дерева [`manual-mode`](../../tools/usb-webcam/manual-mode/),
не FW и не коммит. Независимый verifier: GCC 13.2 `-std=c99 -Wall -Wextra
-Werror`, builds 0/0, runs 0/0; [`resource.py`](../../tools/usb-webcam/manual-mode/resource.py)
roundtrip 62 400. В модели Files — default; явный выбор до attach backend не
запускает, attach выбирает ровно один режим, active reject, callback только
при accept; preferences не записываются кодом. Реальные callbacks, layout,
USB и камера не проверены. Отдельно geometry stock `0x25d` `(120,120,520,120)`
с proven fixture/manual layout binding — припас для будущей интеграции, не
готовность USB4.

Независимый one-pass verifier скопировал временный prototype; SHA C sources
совпал с рабочим [`manual-mode`](../../tools/usb-webcam/manual-mode/). Два DLL
compile — 0/0, whole run — 0. Одна RAM trace: builder/resolver → штатный ARM
draw → `0x237` → ARM dispatcher → C select=1 → ACK → CONNECT → UVC entry
`0xa04b6050`; MSC=0, поздний select=0. Stock owner/table/SetupPref/sector
не изменились. GUI init, bindings, queue/ACK/MODE bridge моделировались;
renderer исполнялся на ARM, backend не запускался. Фактическое меню, Windows,
кадры и прошивка не проверены.

Независимо проверен [`integration-fixture/run.py`](../../tools/usb-webcam/manual-mode/integration-fixture/run.py)
из чистой копии: success — код 0, absent — 77, bad SHA — 1. В одной трассе
builder/resolver→ARM draw→click→C/ACK→CONNECT→UVC entry; MSC 0, stock
owner/table/SetupPref неизменны. DLL compile и очистка temp прошли, исходные
файлы не изменились. GUI activation/layout/IO/queue/ACK/MODE — fixture, не
реальный экран или кадры.

Практическая ARMv7 EABI5 сборка в Debian Docker: GCC 12.2.0-14, Cortex-A9,
soft-float, `-ffreestanding -Werror`; relocatable ELF32 LE, `.text` 1296,
`nm -u` пуст. SHA-256 `c174ebe65999757778ab7d833086a5625a507c6c0947c2b0f6ce2660d599746a`.
Независимый verifier связал в Debian Docker GNU ld (код 0) и выполнил одну
сцену Unicorn (код 0, 308 ARM-инструкций): builder/resolver→ARM draw→click
`0x237`→ARM select=1→modeled ACK→CONNECT→ARM connect=2→stock UVC entry;
MSC=0, late reject, owner/table/SetupPref стабильны. Host DLL выбор не делала.
Активный GUI/layout/queue/MODE — mocks; экран, кадры и прошивка не проверены.

Финальная воспроизводимая цепочка: [`build.ps1` и `link-unicorn.ps1`](../../tools/usb-webcam/manual-mode/arm-build/)
создали ARM GCC 12.2.0-14 object с прежним SHA `c174ebe6…59746a`;
Debian ARM none-EABI binutils 2.40-2+18+b1 собрал scratch ELF (link code 0),
SHA-256 `46df7b54cdbcbd150a5a44acf7387d4dba1e1434b69bc83e585d1cd5c0e12570`.
Независимый verifier взял свежий ELF:
[`run.py --arm-elf`](../../tools/usb-webcam/manual-mode/integration-fixture/run.py)
завершился кодом 0: ARM select=1/connect=2, UVC entry, MSC=0, stock state
неизменён; host DLL не запускалась. Ранее CLI controls: 77/1. Выводов для
штатного меню, native кадров или recovery нет; временные Docker-контейнеры удалены,
артефактов в репозитории нет.

Новый source [`rtos-binding`](../../tools/usb-webcam/manual-mode/rtos-binding/):
host strict test — code 0; Docker ARM Cortex-A9 freestanding relocatable —
code 0, undefined symbols отсутствуют, object SHA-256
`8e1f8f1b5ab06429b3934b9b154025b471d608701fa726db0afa99f0b971529c`.
Независимый `queue_probe.py` (temp, code 0) проверил штатную AppHandler queue
128×16, копирование/FIFO, full=`0xb` и 128 извлечений; fixture request+ACK
прошли очередь, ARM action 2 после CONNECT. Verifier не подтвердил provenance
связи ELF `3aea3c24…181f3c29` с объектом. Clock/logger/sentinel/ACK route —
mocks, stock backend не запускался. Production ID/runtime binding не готовы;
камера и прошивка не проверялись.

Независимый one-run `combined.py`, code 0: штатная AppHandler FIFO
request→ACK→CONNECT дала ARM decision 2, stock UVC entry `0xa04b6050`,
MSC=0; CONNECT-first дала decision 1 и MSC entry `0xa04b4d68`, поздний
request 0. SetupPref/model sector/original menu table неизменны. Источник —
repo `rtos-binding`, object SHA `8e1f8f1b…971529c`; ELF provenance отдельно
не воспроизведён. Sentinel dispatcher и GUI/ACK route — fixture; ввод
AppHandler после фильтров, остановка перед backend. Не готовый image, не
real UI или physical frames.

Ветка [`manual-mode/admission`](../../tools/usb-webcam/manual-mode/admission/):
без production queue ID/ACK, атомарно фиксирует mode до enqueue. Docker
Cortex-A9 object SHA `7c24c0e1…fa89fa13`, compile 0. Verifier `interleave.py`
(temp, code 0) сверил `.text` object/ELF. Реальный stock enqueue/dequeue обоих
порядков дал UVC entry, MSC=0, repeated claim=0; full enqueue `0xb` — backend
не вызван. Prefs/sector/menu table неизменны. Свежесть тех же 16 байт проверена
только последовательной fixture; scheduler/shared RAM, GUI/camera/stream не
проверены. Модель подтверждает отсутствие flash/settings; кандидата нет.

Независимый repo [`fixture/run.py`](../../tools/usb-webcam/manual-mode/admission/fixture/run.py):
valid — code 0, missing ELF — 77, bad ELF — 1. Object
`7c24c0e1…fa89fa13`; pinned test ELF `f1eda30b…36e7e97a`. Одна сцена:
stock builder/resolver→ARM draw→click `0x237`→ARM sync→stock producer/queue
→early claim 2→UVC entry; MSC=0, без synthetic request/ACK events.
Prefs/sector/menu table неизменны. Active/layout/touch/ready/mode bridge/coherence
— fixture; нет реального UI, камеры, кадров или production patch. Recovery
prerequisite остаётся.

Финальный direct-admission offline cycle: [`build-admission-unicorn.ps1`](../../tools/usb-webcam/manual-mode/arm-build/build-admission-unicorn.ps1)
build/link exit 0 в Docker Debian GCC 12.2/GNU ld 2.40; object
`7c24c0e1…fa13` и scratch ELF
`f1eda30bce7708eb5ce485d12ed8716fed3dfeb85ee01ac1a44a935736e7e97a`
совпали с pin. Независимый прогон [`fixture/run.py`](../../tools/usb-webcam/manual-mode/admission/fixture/run.py)
на свежем ELF exit 0: ARM draw/click→admission→stock CONNECT queue→UVC entry,
MSC=0; prefs/sector/menu неизменны. Созданные Docker containers/volumes отсутствуют.
Это source/offline proof, не firmware/UI video; MMU/shareability/affinity и
recovery не доказаны. Аппаратную пробу не начинать.

### Независимая сверка штатного USB UI

Verifier независимо сверил RTOS при SHA-256
`c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141`:
ресурс `0x170` — `USB: USB UVC`, значение `3` в таблице `0xa06af544`;
дескриптор `0xa06af0f8` связывает setter `0xa017d0ac`. Статически штатное
условное подтверждение пишет `SetupPref+0x77` и вызывает условный путь
сохранения; динамически это не воспроизводилось.

Независимый Unicorn 2.1.4 в изолированной копии — **7/7**, включая отказ
штатной таблицы принять тестовый `0x237`; расширенное меню и callback —
модель. Доступность обычному пользователю, реальный ID события и фактическая
запись не доказаны. Найденный штатный путь нельзя считать сеансовым.
Следующий офлайн-шаг — установить активацию дескриптора и реальное событие
подтверждения. STOP на камеру и карту сохраняется: нужны отдельный независимый
допуск точного комплекта и явное разрешение владельца
([граница передачи USB](049-9-ручной-сеансовый-выбор-режима-webcam.md#независимая-проверка-границы-передачи-usb),
[допуск](../testing.md)).

### Статическая сверка двух сеансов Ghidra: маршрут касания

В двух сеансах `yi-ghidra` метаданные Ghidra для
`_part_lrtos.a9s` указывают SHA-256
`c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141`,
`ARM:LE:32:v7` и базу проекта 0. Рабочие адреса RTOS используют базу
`0xa0100000` и требуют пересчёта; отсутствие автоматических xrefs не является
доказательством отсутствия связи.

`0xe0020003` — одиночное касание. Ветка AppHandler `0xa019de0c–0xa019de20`
передаёт событие и координаты callback по смещению `+0x28` текущего приложения.
Дескриптор выбирается до получения сообщения через `0xa01881f4`, текущий ID
находится по `0xa104e594`, таблица — по `0xa104e5a0`. Статически подтверждена
запись текущего ID на ветке `0xa0188360`.

При штатном последовательном порядке регистрации `app_usb_msc` получает ID 6
(`0xa019d700`); его дескриптор — `0xa06ade3c`, callback `0xa0175348` для
касания возвращает 0. Это режим Files; связь с экраном настройки `0xa06af0f8`
не установлена. Активное приложение USB-настройки, преобразование касания в
событие подтверждения и фактическая запись настройки не доказаны. Эксперимент
не запускался; STOP на камеру и SD сохраняется.

Последующая проверка `yi-ghidra` подтвердила, что поле `+0x2c` структуры
`0xa06af0f8` ведёт к вызовам `0xa017c030(0, 0xb)` и `0xa0176628(2, 0)`.
Связать эту цепочку со строкой `gui_setup_usb_configure` (`0xa0541844`) и
конкретным приложением не удалось. На офлайн-стенде нужно зафиксировать
текущий ID и соответствующую запись таблицы при штатном открытии экрана,
затем проверить вызов `+0x28` этого приложения после обычного касания.
