# Start request и регистрация UVC FIFO

Область — exact marked 2749r, SHA-256 по metadata Ghidra
`38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`;
mapping `0xa0100000–0xa0824f67`, metadata imageBase 0. Это статический
анализ, не readback камеры. См. [идентичность и границы](../README.md#идентичность-и-адреса).

При выполнении соответствующих guards `a02333ac` отправляет запрос
`e2001005`; return отправителя не является результатом actual start.
Отдельный путь UVC setup при пустом `*a142fb60` вызывает FIFO create;
caller не проверяет его status. `a142fb60` хранит FIFO output и не равен
другому слову `a142fb50`. FIFO handle не доказан как encoder/stream handle.

Доставка запроса, фактический start и его корреляция с FIFO остаются
неустановленными. См. [start dispatch](../evidence/rtos-start-dispatch-20261219.md),
[UVC class](../uvc-class.md), [очередь кадров](../frame-queue.md) и
[атрибуцию encoder](start-attribution.md). Описания статических путей
не являются разрешением на запуск камеры.

Происхождение извлечения: локальный неотслеживаемый отчёт
`docs/wiki/evidence/diag-start-registration-contract-20261220.md`, разделы
«Идентичность и первичные данные», «Таблица событий и точек наблюдения»
и «Условия результата и разделение объектов». Его первичные экспорты
перечислены в `F:\TEMP\opencode\yi-preserved-20261219\diag-start-registration-contract-20261220\`;
они не входят в репозиторий. Отслеживаемые источники выше позволяют
проверять смежные контракты, но не заменяют эти первичные экспорты.
