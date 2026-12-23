# Наблюдения: не объединять сеансы

| Сборка и отдельная проба | Наблюдение | Чего оно не доказывает |
|---|---|---|
| `2749r`, один H.264 probe | DirectShow: `Could not run graph`; владелец сообщил штатную работу после. | Запуск потока без кадров и HRESULT неизвестны. [089](../experiments/089-install-2749r.md) |
| `2751r`, без USB | Одна 63-байтная строка `uvcdiag`, маска 0. | Работу Webcam и последующий формат `U`. [Отчёт](../../experiments/usb-mode/results/diag-shell-command-offline-20261221.md) |
| `2752r`, серия Webcam | 32 валидные строки `U`, маски 0; FFmpeg timeout без кадров. | Точное перекрытие серии с захватом и причину. [Карточка](../../experiments/usb-mode/results/diag-tick-u-2752r-offline-20261222.md) |
| `2752r`, другая проба без SD | DirectShow Running без sample; `Stop()` не вернулся до watchdog. Отдельная UCX-проба: COMMIT и 16 отменённых bulk IN длиной 0. | Отсутствие payload во всех сценариях или причину. См. [Windows](windows.md). |
| `2753r`, Webcam | 32 строки раннего `U`, маска `38h`: возврат queue sender 0, вход приложения и REC49. | Успешный запуск производителя, привязку всех полей к COMMIT или наличие кадра. [Отчёт](../../experiments/usb-mode/results/diag-early-markers-2753r-offline.md) |
| `2754r`, Webcam | `V`: событие `08h`, `ffffffff` в слоте 3; LiveViewStop вернул `−1` перед localbusy. ПК не получил sample. | Конкретную внутреннюю ветвь stop. [Отчёт](../../experiments/usb-mode/results/diag-rec49-outcome-2754r-trial.md) |
| `2755r v2`, Webcam | `W`: 32 строки, `check=21h`, возврат start не зарегистрирован; sample нет. Владелец сообщил о зависании и выключении долгим нажатием. | Достижение вызова start, причину зависания и состояние после выключения. [Отчёт](../../experiments/usb-mode/results/rec49-cold-2755r-v2-trial.md) |

Установка поздних образов основана на сообщении владельца, не readback.
Files и Wi-Fi Live на `2755r v2` не проверены. Отсутствие события при
неизвестном покрытии — UNKNOWN, не доказательство отсутствия вызова.
