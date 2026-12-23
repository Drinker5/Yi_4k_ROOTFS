# Диагностика 2749r–2752r: ограничения ранних вариантов

Срез 20–22.12.2026. Сохранён для проверки прежних решений.
Размеры относятся к конкретным вариантам компоновки. Для воспроизведения
полной истории: `git show 7a8e5f0:docs/current-state.md` (строки 70–279)
и `git show 7a8e5f0:docs/roadmap/video-diagnosis.md` (439–804).
Имена в последней колонке обозначают локальные отчёты `diag-<имя>-20261220.md`
в `docs/wiki/evidence/` или `experiments/usb-mode/results/`. Они доступны
в исходном рабочем дереве, в Git их наличие не предполагается.

## Резерв 520 байт

| Вариант | Измерение и граница | Локальные отчёты |
|---|---|---|
| Compact | 404 кода + 116 данных, 8 записей, стек 72. Совпадение страницы условное. Согласованность снимка и запас стека не доказаны. | `layout`, `compact-memory-contract` |
| ON/OFF | 476 кода + 116 snapshot + 12 authority, стек 40. BUSY не означает OFF; снимок только под lock при OFF, revoke может остаться pending. | `control-model`, `control-arm` |
| Allocation | Адаптер 492 отдельно. Release с нулём остаётся неподтверждённым. Условное выделение данных не разрешает размещать код. | `allocation-contract`, `alloc-arm` |
| Вместе с allocator | 1548 кода + 20 контекста, превышение 1048 до выгрузки; данные 256, request 288. Перекомпоновка места не добавила. | `integrated-module`, `full-placement` |
| RPC | Буфер ответа условно вмещает 116 при request 1904. Минимум 1004 до регистрации, с handler и регистрацией 1164: превышение 644. ID, стек и публикация не подтверждены. | `linux-control-ipc`, `rpc-reply-lifetime`, `rpc-layout-floor`, `joint-rpc` |
| Poweroff | 436+20+64 без caller, 856 с конфигом; Thumb start 512, USB 508, вместе 600. Нет барьера Shell → UVC. Запись при выключении исключена владельцем. | `poweroff-budget`, `poweroff-config-budget`, `poweroff-thumb-split`, `start-preflight`, `rtos-native-log` |
| Live SD | `start_live_sd` 648, без конфига 388. В обычной задаче кандидат `a02a66f4` после mutex. Проверка тома и eject синхронизируются раздельно. | `live-log-worker`, `sd-live-write`, `thumb-start-live-sd` |

`full_live_sd_on` 476/520, SHA-256 контейнера
`8ffb683635af5ed4a975915cf2795fd143657b86ffe0010c035716387db33f54`
(`full-live-sd-offline`, `full-live-sd-install-preflight`). Отдельный вариант
520/520 после REMOVE проверяли один раз после решения владельца о рисках:
Webcam перечислилась, тайм-аут H.264 за 12 с, после отключения и выключения
`UVCFULL.BIN` не найден. Нет доказательства окончания I/O или причины отказа;
воспроизведение без нового наблюдения исключено (`diag-one-shot-remove-admission-20261221.md`).

## Почему резерв не расширяли

- `[a064e700,a064f000)` не признан свободным: нули, mapping, zero loop и object reader
  не устанавливают владельца (`memory-expansion`, `startup-records`).
- Увеличение на 1164 дало бы payload `0x7253f4`, end `a08253f4`. Гипотетическое
  округление чтения оставляет 152 байта. Обработка дескриптора не доказывает
  резерв RAM. Не установлены runtime PTB, источник длины и границы SYS_SW
  (`rtos-expanded-layout`, `tail-descriptor-consumer`, `sys-size-contract`).
- Task хранит вход в штатный text. XN=0 не подтверждает загрузку кода.
  RPC заимствует startup pool `a0fd7114 → *a13a23e4 → cfg+74 → *a17e014c`,
  backing `[c1100000,dc000000)`. Повторный startup очистил бы control до create
  (`dynamic-code-placement`, `rpc-pool-provenance`, `rpc-pool-lifecycle`).
- Прямой цикл RootTask не повторяет startup. Начальный NULL `[a144dab0]`
  подтверждён, но writer и повторный вход через `a02a79b0` не исключены.
  В 27 контекстах проверены 1546 инструкций и 911 P-code PC; остаются косвенные
  вызовы и aliases (`boot-manager-reentry`, `root-callback-producer`, `root-callback-interproc`).

## Почему перешли к серии

`autoexec` может исполнить префикс до проверки всего файла. Общий маркер
логирования не подходит для разрешения записи (`native-arm-control`).
Одиночный снимок не устанавливает момент начала Webcam.
[Частота](../wiki/evidence/diag-2751r-tick-rate-20261221.md),
[сырые тики](../wiki/evidence/diag-snapshot-raw-tick-20261222.md) и
[признак завершения](../wiki/evidence/diag-tick-series-completion-20261222.md)
объясняют выбор [серии на 2752r](2752r-trials.md). Локально сохранились
`diag-oneshot-timer-20261220.md` и `docs/state/diagnostic-resume-20261220.md`.
Решение по формату не закрывает вопрос принадлежности событий одной сессии.
