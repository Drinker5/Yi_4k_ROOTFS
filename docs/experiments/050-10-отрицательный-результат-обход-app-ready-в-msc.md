## 10. Отрицательный результат: обход APP_READY в MSC

На базе `a87335cab6ae46cabd32f31dcbebb92a6c32b45c` независимый verifier
провёл [`test-msc-app.py`](../../tools/usb-debug/reboot/test-msc-app.py) в
Unicorn: 11/11, код 0. ARM-путь `REMOVE→USB_REMOVED→SHUTDOWN` подтвердил
`ClassUnHook`, сброс бита регистрации и вызов заглушки освобождения буфера.
Отдельно воспроизведён обход: stale `CONNECT` до `APP_READY` достигает
`0xa04b4d68`; контроль без CONNECT завершился кодом 0 без повторного backend
start. PASS означает воспроизведение обхода, не PASS барьера: FIFO/VBUS и
backend — заглушки; карта, IRQ, USB и Live не проверялись.

Связанный UI-blocker: штатный GUI создал таблицу, но конфигурация платы
`0x5aa55aaa/0x122` не подтверждена для точного локального/публичного fixture;
экранная подпись не проверена ([UI-модель](../../tools/usb-webcam/rtos-ui-model/README.md)).

Отдельно проверен положительный контрактный mock [`session-fence`](../../tools/usb-webcam/session-mode/session-fence.c)
и [тесты](../../tools/usb-webcam/session-mode/test-session-fence.c): на той же
базе независимый verifier получил 5+4, код 0; общий
[`test-offline`](../../tools/usb-webcam/test-offline.sh) включён в прогон.
GCC 11.4 `-Werror` с ASan/UBSan завершился кодом 0. При отключении проверки
generation в копии stale CONNECT дал assertion (код 134). Mock отфильтровал
stale и принял fresh после `RELEASED` и owner ack; проверены generation
reset/timeout и возврат Files. Это не реальная квитанция или RTOS fence;
карта, IRQ и Live не получили PASS. Запись фиксирует эти тесты и может быть
уточнена после смежной статической проверки.

Независимый verifier в изолированной копии проверил повторный вход: GCC 11.4
`-Werror`, ASan/UBSan, 5+6+2, код 0. Прежний снимок рабочего дерева
(не HEAD) давал assertion 134 при каждом delayed activate/reentrant preflight.
Теперь token привязан к активной попытке и проверяется до и после callbacks.
Изменения не внесены в репозиторий. Это защита программного состояния/mock,
не внешних побочных эффектов callback, cold seed или реального USB; waveform
не проверен.

