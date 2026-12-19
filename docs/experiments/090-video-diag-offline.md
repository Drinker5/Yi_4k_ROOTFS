# 090. Диагностика видео: exact 2749r и изолированное ядро

## Граница этапа

Это переданные проверенные офлайн-результаты и состояние прочитанных файлов,
не наблюдение камеры и не доказательство причины отказа. Аппаратного readback
нет; [089](089-install-2749r.md) описывает единственную исчерпанную пробу.
Диагностическая прошивка не собрана и ядро в неё не интегрировано.

## Exact RTOS и порядок доступа

По результатам анализа raw 2749r с SHA-256
`38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`
импортирован в Ghidra; AutoAnalysis completed, exit 0, timeout false.
Проект:
`F:\TEMP\opencode\yi-preserved-20261219\ghidra-marked-1077e77bdc2f43fbb5a31af6f931cca1\MarkedRTOS.gpr`;
программа `/yi-localbusy-v2-2749r-marked.a9s`, `ARM:LE:32:v7`,
сегмент `0xa0100000–0xa0824f67`. Metadata imageBase равен `0`, это не
начало указанного сегмента. Привязка raw к контейнеру описана в
[сборке 2749r](../../experiments/usb-mode/results/marked-container-20261219.md);
она не заменяет аппаратный readback. Ошибки прежней привязки 085/086
исправлены в [087](087-rtos-binding-correction.md).

По reverse engineering этого exact файла: `open` `0xa032e0c8` →
`0xa033a210(path,mode)`, `read` `0xa032e0d4` →
`0xa033a2ac(buf,size,count,handle)`, `close` `0xa032e0d0` →
`0xa033a1e0`. Наличие ABI не доказывает безопасного доступа к SD.
`autoexec` не гарантирует ранний gate. Асинхронный manager: entry
`0xa01e51d4`, queue `0xa1390180`, request `0x98010003` → mount
`0xa0223a24`, completion `0x98018003(result,slot)`. Чтение в manager
не принято из-за очереди и ownership SD; нужны worker и доказанное
стабильное разрешение доступа с корректным revoke.

Отчёт boot-order для exact raw использовал временную копию теста со сменой
ожидаемого hash; репозиторный тест по-прежнему рассчитан на stock. Результат
временного прогона нельзя приписывать неизменённому тесту репозитория.

## Portable core и проверки

Четыре файла отслеживаются с коммита `32e33f1`; приведены изменённые после
него байты рабочего дерева, не интеграция в firmware:

| Файл | SHA-256 текущих байтов |
|---|---|
| [video-diag-core.h](../../tools/usb-debug/device/video-diag-core.h) | `dfd8a57613ae2706c2cfd7456cea68e6d78b2ab4adf9a2528015b1cba66bbbbe` |
| [video-diag-core.c](../../tools/usb-debug/device/video-diag-core.c) | `15332cbf4d9a99f569828531e87f10bca84fc4e2e4adccaa9c1be661f89652f7` |
| [test-video-diag-core.c](../../tools/usb-debug/device/test-video-diag-core.c) | `c5f62707d72ea299eb72ab6f01480889bb8bfce41cc0a11e351b44e8e12a60cc` |
| [README-video-diag-core.md](../../tools/usb-debug/device/README-video-diag-core.md) | `0a76c99ef7c63ff14eee138136b1cd867f79c7c21a743007ee08f1e5c81deefb` |

Изолированное portable core предлагает строгий ASCII-конфиг, default OFF,
включение только при утверждённом вызывающим `READY`, 16 записей, насыщаемый
счётчик потерь и revoke. Legacy config выбирает ALL, v2 — lifecycle или ALL.
Schema 1 содержит метаданные negotiation, start/stop, subscription, producer,
descriptor, USB, queue, timeout и loss; C API и layout изменены, совместимость
не обещана, схема в памяти не является wire ABI. Имя `video-diag.cfg` и форматы из README —
предложение модели, не установленный интерфейс прошивки. Core не доказывает
SD ownership, не открывает карту и не выполняет hooks, сериализацию или
выгрузку; синхронизация, разрешение на чтение и ограничение задержки reader
остаются ответственностью будущего адаптера. Уникальность идентификаторов
ядро не устанавливает. Метаданные событий не должны содержать payload.

Чистый classifier на синтетических трассах выбирает направления pre-start
failure или producer/buffers, не причину на камере. Закрытие окна и полнота
захвата — отдельные утверждения вызывающего; их истинность и события, не
переданные в core, не проверяются. При отклонённых некорректных активных
событиях неполнота sticky; loss и неполнота дают UNKNOWN. Любое USB-событие
даёт UNKNOWN до появления корреляции; completion не доказывает приём host.

В предыдущем ревью P1/P2 не было, ASan/UBSan воспроизведены до тогдашних
исправлений P3; последующая схема проверена отдельно. По переданному итогу
независимо перепроверены исправления P2 ложного PRESTART и P3 повторного
descriptor; обычный и `NDEBUG` ASan/UBSan и review harness прошли. Точные
команды core-тестов и ожидаемый вывод —
в [README](../../tools/usb-debug/device/README-video-diag-core.md#offline-video-diagnostics-core--proposal-not-firmware-interface).

Открыты worker и стабильное SD permission/revoke, покрытие event hooks,
экспорт и сериализация, host-корреляция, ARM и сквозной контракт. STOP аппаратуры
сохраняется, PnP-OFF закрыт; отдельного разрешения на установку нет.
