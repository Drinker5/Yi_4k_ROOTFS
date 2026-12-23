# Карта видеотракта Webcam

Это карта доказанных локальных контрактов, а не утверждение, что вся цепочка
работает в одной аппаратной сессии. [Версии](../../firmware/versions.md) ·
[наблюдения](../../diagnostics/observations.md) · [текущий план](../../roadmap/video-diagnosis.md).

1. **UVC COMMIT → сообщение → REC49.** На ПК COMMIT наблюдался в отдельной
   пробе `2752r`; в `2753r` записан вход REC49. Их нельзя объединять в
   одну сессию. [UVC](../uvc-class.md) · [граница и диспетчер](../video-path.md).
2. **REC49 → LiveViewStop → delete.** В `2754r` stop вернул `−1`, REC вышел
   до localbusy; источник внутри stop неизвестен. [Сравнение](../evidence/diag-2754r-prelock-status.md).
3. **Инициализация → ConfigVinMain → LiveViewStart.** `2755r v2` допускает
   setup пустого тракта после проверок. `check=21h` не доказывает, что был
   достигнут start; его возврат не записан. [Контракт](../evidence/rec49-cold-2755r.md) ·
   [правки](../../firmware/patches.md).
4. **FIFO → очередь → USB submit.** Существуют локальные статические
   контракты регистрации и передачи; готовый descriptor, доставка в runtime
   и USB completion не следуют из возврата submit. [Общий контракт](../video-path.md) ·
   [очередь](../frame-queue.md) · [submit](../usb-submit.md).

Стенд [084](../../experiments/084-video-path.md) использует подставленные
кадры и не моделирует контроллер и DSP. [087](../../experiments/087-rtos-binding-correction.md)
исправляет атрибуцию образа; вывод о блокировке retry из single-slot модели
не обобщается ([088](../../experiments/088-experimental-uvc-producer.md)).
Удержание буфера и coherency — отдельный открытый [MEM-01](../../state/memory.md).

Локальный источник вне Git: `docs/wiki/evidence/diag-start-registration-contract-20261220.md`.
