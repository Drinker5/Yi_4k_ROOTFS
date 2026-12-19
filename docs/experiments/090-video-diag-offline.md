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

Четыре файла рабочего дерева пока не отслеживаются Git; они не являются
интеграцией в firmware:

| Файл | SHA-256 текущих байтов |
|---|---|
| [video-diag-core.h](../../tools/usb-debug/device/video-diag-core.h) | `6a887fd2e05ef760921a4f1cece5646ecb79aa24a5d430d1d25e3afca5a090f6` |
| [video-diag-core.c](../../tools/usb-debug/device/video-diag-core.c) | `9a08eb6990183901a680e54dd059217cdafeeed06bb10cb2b2d0c183d0517524` |
| [test-video-diag-core.c](../../tools/usb-debug/device/test-video-diag-core.c) | `f4e68b36b68aeb4bd0228176a21f19612a8bb89bd3afe7b0da4b443ea02609be` |
| [README-video-diag-core.md](../../tools/usb-debug/device/README-video-diag-core.md) | `0174a76c942f4e47a8e1896e1c16120560d22319ad53d5af9d39b9dbf38cc94b` |

Изолированное portable core предлагает строгий ASCII-конфиг, default OFF,
включение только при утверждённом вызывающим `READY`, 16 записей, насыщаемый
счётчик потерь и revoke. Имя `video-diag.cfg` и формат из README —
предложение модели, не установленный интерфейс прошивки. Core не доказывает
SD ownership, не открывает карту и не выполняет hooks, сериализацию или
выгрузку; синхронизация, разрешение на чтение и ограничение задержки reader
остаются ответственностью будущего адаптера. Уникальность идентификаторов
ядро не устанавливает. Метаданные событий не должны содержать payload.

По переданному независимому ревью P1/P2 не было, ASan/UBSan воспроизведены
**до** исправлений P3. Затем автор внёс explicit ASCII и `CHECK`, расширил
malformed/boundary tests; по переданному результату обычный и `NDEBUG`
варианты ASan/UBSan прошли. Независимое повторное подтверждение этих
финальных исправлений не заявлено. Точные команды и ожидаемый вывод —
в [README](../../tools/usb-debug/device/README-video-diag-core.md#offline-video-diagnostics-core--proposal-not-firmware-interface).

Открыты worker и стабильное SD permission/revoke, покрытие event hooks,
экспорт и сериализация, host-логирование и сквозной контракт. STOP аппаратуры
сохраняется, PnP-OFF закрыт; отдельного разрешения на установку нет.
