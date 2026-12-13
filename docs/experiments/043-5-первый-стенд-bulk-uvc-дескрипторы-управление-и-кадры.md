## 5. Первый стенд bulk‑UVC: дескрипторы, управление и кадры

Отдельную проверку Live после возврата пропустили по решению владельца. Тест продолжается на ПК с единственным режимом UVC 1.0: YUY2 160×120, 5 кадр/с, 38 400 байт на кадр и 1 536 000 бит/с полезных пикселей. Один bulk IN в VideoStreaming alt 0; `wMaxPacketSize` 64 байта на Full Speed и 512 на High Speed. Максимум **UVC payload** — 512 байт, включая двухбайтный заголовок; это не размер пакета Full Speed. Кадр — 75 полных payload по 512 байт и один последний длиной 152 байта. Проверены смена FID, EOF на последнем payload и восстановление пикселей из захваченных байтов. В этой раскладке короткий последний payload не кратен ни 64, ни 512, поэтому для его границы не требуется ZLP.

Проверка из корня репозитория в WSL2:

```sh
d=$(mktemp -d)
src=tools/usb-webcam
cc -std=c99 -O2 -Wall -Wextra -Werror -pedantic "$src/test-pattern.c" -o "$d/pattern"
cc -std=c99 -O2 -Wall -Wextra -Werror -pedantic \
  "$src/test-bulk-uvc.c" "$src/bulk-uvc.c" -o "$d/test-bulk"
"$d/pattern" 3 "$d/raw.yuy2"
"$d/test-bulk" "$d/capture.bin"
python3 "$src/check-pattern.py" 3 "$d/raw.yuy2"
python3 "$src/check-bulk-uvc.py" "$d/capture.bin" "$d/raw.yuy2"
sha256sum "$d/capture.bin"
```

**Наблюдалось:** проверки `PASS` в WSL2 и Windows (MinGW GCC); ARM-сборка (`zig cc -target arm-linux-musleabihf -mcpu=cortex_a9 -std=c99 -O2 -static`) под QEMU Cortex‑A9 дала те же байты. SHA‑256 синтетического потока `186705c4b61def96d698b49f4595cfba66704e1f4968e8827c56464db4f1808a` совпал во всех трёх средах. Проверены `GET` параметров и отклонение неверного формата, размера запроса и финального Commit с другим интервалом. Python-проверка отклонила повреждённый payload. Перенос счётчика в общий заголовок сохранил прежний хеш 105 кадров. Отдельно `bulk-uvc.c` собрался в ARM EABI5 `.o` (GCC 4.9.4, `-std=gnu89 -ffreestanding -fno-builtin -marm -march=armv7-a -mfloat-abi=soft -mtune=cortex-a9 -O2`); `nm -u` не показал внешних символов.

Стенд не является полным USB-устройством: синтетический файл не передавался по шине; `usb_function`, обмен через EP0, DMA, реальная частота, отключение и повторное подключение требуют отдельного теста. Ни `.ko`, ни файлов для карты этот опыт не создаёт. Для отмены удалить временные файлы ПК.

