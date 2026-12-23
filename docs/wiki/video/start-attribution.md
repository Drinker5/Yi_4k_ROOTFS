# Ordinary encoder: start и граница атрибуции UVC

Для exact 2749r обычный primary VideoEnc и UVC FIFO могут при заданных
условиях использовать одинаковое значение identifier. Само равенство не
доказывает связь с конкретным запросом UVC: выбор sender element,
доставка сообщения и принадлежность одному lifetime не установлены.

Адрес primary object может повторяться после cleanup/recreate; один pointer
не является идентификатором сессии. Корреляция `(pointer, generation)`
потребовала бы доказанных границ поколения и учёта конкурентности и потерь;
проверенного session token здесь нет.

В ordinary worker return нижнего вызова доступен до затирания `r0`, но
его нельзя автоматически приписать UVC request или назвать подтверждением
аппаратного старта. `actual_start_result` конкретной UVC-сессии остаётся
UNKNOWN. Источники: [encoder control](../encoder-control.md),
[start dispatch](../evidence/rtos-start-dispatch-20261219.md),
[видеотракт](../video-path.md) и [start/FIFO](start-fifo.md).

## Граница Webcam

По локальному отчёту `diag-webcam-attempt-boundary-20261220.md`, регистрация
callback не устанавливает порядок между `a021d6cc` (create), `a04703b4`
(registration), `a046d660` (lower-start) и возвратами submit. Даже один
callback нельзя однозначно связать с Windows Run без общего идентификатора
и проверки повторов. Для следующей сборки см. [срез 2752r](../evidence/diag-2752r-commit-rec-boundary.md).

Происхождение извлечения: локальный неотслеживаемый отчёт
`docs/wiki/evidence/diag-start-registration-contract-20261220.md`, разделы
ordinary producer, identity и lifecycle attribution. Первичные экспорты
и проверки находятся вне репозитория в
`F:\TEMP\opencode\yi-preserved-20261219\diag-start-registration-contract-20261220\`;
отслеживаемые источники выше не заменяют их.
