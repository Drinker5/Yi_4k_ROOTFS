# Диагностика Windows

[Раздельные отчёты, идентификаторы и хеши четырёх проб 2752r](2752r-trials.md).

| Проба | Факт | Ограничение |
|---|---|---|
| `2749r`, FFmpeg/DirectShow | Ошибка открытия графа; HRESULT и graph state не сохранены. | Не приравнивать к Running без кадров. [Разбор](../../experiments/usb-mode/results/dshow-open-failure-analysis-20261219.md). |
| `2752r`, первый stage probe | `FindPin(Input)` вернул `VFW_E_NOT_FOUND` до соединения фильтров и Run. | Ошибка probe на ПК не объясняет прошлый FFmpeg timeout. |
| `2752r`, исправленный stage probe, отдельная попытка | H.264 1280×720/30; `Run=S_FALSE`, `GetState=S_OK`, Running; 10 секунд без sample, `Stop()` не вернулся до watchdog. | Состояние камеры после watchdog неизвестно; граф отличается от FFmpeg. |
| `2752r`, отдельная UCX-проба | Успешный COMMIT, 16 отменённых bulk IN с длиной 0. | Это события этой трассы, а не доказательство причины на камере. |
| `2754r` / `2755r v2` | В отдельных пробах sample не получен. | Не переносить Windows и RTOS значения между сессиями. [2754r](../../experiments/usb-mode/results/diag-rec49-outcome-2754r-trial.md) · [2755r v2](../../experiments/usb-mode/results/rec49-cold-2755r-v2-trial.md). |

Сохранять идентификатор запуска, полный stdout/stderr, результаты `Run` и
`GetState`, состояние графа и первую отметку sample. Watchdog завершает
процесс ПК, но не гарантирует завершение `Stop()` или состояние камеры.
Первичные материалы `webcam-2752r-dshow-pin-v2` и UCX находятся локально в
`F:\TEMP\opencode\yi-preserved-20261219\` рядом с результатами `2752r`;
они не являются отслеживаемыми файлами Git.
