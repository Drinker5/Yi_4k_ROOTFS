# 088. Experimental UVC: callback, producer и границы гипотез

Промежуточный офлайн-анализ, переданный исследователями; камера не
исследовалась. База Ghidra — raw `F:\TEMP\opencode\yi-rtos-523634af.experimental.a9s`,
SHA-256 `523634af1198d5929cd7e5542fde6e5e95c16016d26789c72fd21ff56acae4c7`,
база raw `0`. Связь raw с контейнером и отсутствие аппаратного readback —
в [087](087-rtos-binding-correction.md). Адреса ниже — raw offsets, кроме
явно обозначенных указателей и глобальных адресов.

## Инициализация и callback

По переданному анализу Ghidra USB init `0x92474` при `setting+77 == 3`
вызывает `0x133608`. Зарегистрированный callback pointer `0xa0233340`
соответствует raw `0x133340`. Callback через глобальный `0xa1a4d174`
вызывается wrapper `0x3c9bac` из `0x3c8214`. При subtype 6 callback
пропускает сообщение, иначе ставит `0xe2001005` с размерами.
Получатель и preview gate пока не найдены: маршрут не установлен целиком.

## Готовый дескриптор и гипотеза о флагах

По переданному анализу публикация `0x352254` принимает готовый 32-байтовый
дескриптор и не запускает кодек; сама публикация не доказывает наличие payload.
Ограничения наблюдений ПК 082 и проверки форматов — в
[отчёте о контракте дескрипторов](../../experiments/usb-mode/results/082-descriptor-contract-report.md).

По последнему сообщению arm-analysis, stock и experimental различаются
3359 байтами ([сверка артефактов](087-rtos-binding-correction.md));
в raw `0x11e210` различие — `MOV r0,r4` → `MOVS r0,r4`. Код генерации
связывает изменение с областью REC flag `0x2910c–0x29114`, но прохождение
`CPSR.Z` через trampoline не проверено. Это гипотеза, не аппаратная причина;
исправление не выбрано.

## Парный отказ регистрации FIFO

[Парный отчёт стенда](../../experiments/usb-mode/results/registration-failure-compare-20261219.md#paired-pool-confound-closure):
при одинаковых fixtures отказ выделения оставляет `FB50=1`, `FB60=0` и первый
слот активным. В том же 22-slot pool повторная регистрация проходит через
второй слот. Предыдущее наблюдение блокировки retry относилось к single-slot
fixture и не обобщается; вывод о блокировке retry снят. Это Unicorn-модель с
подстановками, без sender, камеры, кодека, DSP и USB-контроллера. Достижение
sender при отказе не измерено; причина тайм-аутов не найдена.

## Контракт форматов и граница модели consumer

Встроенная таблица кандидата содержит MJPEG 848×480 и H.264 1280×720 с
интервалом 333333 (100 нс). Фактические descriptors, PROBE/COMMIT и Windows
media type сеанса 082 не сохранены. `packets=0 decoded=0` в FFmpeg не
доказывает отсутствие USB payload. [Отчёт](../../experiments/usb-mode/results/082-descriptor-contract-report.md),
[парсер](../../experiments/usb-mode/results/check-082-descriptor-contract.py),
[вывод](../../experiments/usb-mode/results/check-082-descriptor-contract.txt).

В [consumer drain](../../experiments/usb-mode/results/consumer-drain-20261219/report.md)
ARM consumer `A0452B68` запрашивает очередь `A3000E5C`, а захваченные sends
направлены в `A19662BC`. Без установленного контракта алиасить их нельзя.
Нулевые dispatch и sender — пробел модели, не отказ прошивки. Проверены SHA-256
[скрипта](../../experiments/usb-mode/results/consumer-drain-20261219/check_uvc_fifo_link.py)
`94021eaff2e74f58cf19c61de78e591b48f9c257767321c05159851fd4a23e14`
и [трассы](../../experiments/usb-mode/results/consumer-drain-20261219/trace.txt)
`b5d28217566ea71fb176caeea7c967eb728a67afa14b335ee029a2a6ef2efbf0`.
Приведённый внутри отчёта хеш отчёта не соответствует текущим байтам:
это устаревшее значение, а не требование совпадения файла с собственным
самохешем. Для текущей версии внешнее измерение SHA-256 —
`7d256bdecb92ceb8e556c94d22cef2fbb3cf6b7b454208b6d05c8fd979c0cb65`.
Скрипт и трасса проверяемы независимо по хешам выше.
