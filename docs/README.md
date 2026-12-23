# YI 4K · карта документации

## Начать работу

1. [Текущее состояние](current-state.md) — установленная сборка, последний результат, ограничения.
2. [План диагностики](roadmap/video-diagnosis.md) — следующий вопрос и критерии проверки.

Для уточнения цели см. [критерии USB Webcam](usb-webcam.md).
Дальше выберите строку по задаче. Исторические разрешения повторно не действуют.

## Где искать ответ

| Вопрос | Что открыть |
|---|---|
| Где мог остановиться запуск? | [Видеотракт](wiki/video/README.md) → [последняя проба](../experiments/usb-mode/results/rec49-cold-2755r-v2-trial.md#что-различает-этот-результат) |
| Как отличить ревизии и понять правку? | [Сборки](firmware/versions.md) → [изменения RTOS](firmware/patches.md) |
| Как воспроизвести базовую сборку? | [Linux и rootfs](build.md) · [размещение патча в образе 429728b6](experiments/080-итог-проверки-памяти.md) |
| Как кадр попадает в USB? | [Очередь](wiki/frame-queue.md) → [USB submit](wiki/usb-submit.md) |
| Что действительно видели на ПК и в RTOS? | [Наблюдения](diagnostics/observations.md) · [Windows](diagnostics/windows.md) · [журналы](diagnostics/log-formats.md) |
| Что уже исключено? | [Известные проблемы](diagnostics/known-issues.md) → [каталог опытов](experiments.md) |
| Где контракты других подсистем? | [Wiki](wiki/README.md) · [платформа](hardware/platform.md) · [ядро](hardware/kernel-usb.md) · [передача USB](hardware/usb-handoff.md) |
| Как оценивать будущую пробу? | [Испытания](testing.md) · [возврат](recovery.md) · [подготовка](hardware/recovery.md) |
| Как сохранить результат? | [Регламент](analysis-workflow.md) · [структура и проверка документов](documentation-layout.md) |

## Архив

Общий анализ отложен: авторски 16/20, подтверждено 16/20. [Критерии](firmware-analysis-plan.md) ·
[покрытие](wiki/coverage.md) · [итоговая проверка](wiki/evidence/firmware-plan-final-audit-20261220.md).
Для вопросов о прежних решениях см. [историю Webcam](webcam-next.md).
