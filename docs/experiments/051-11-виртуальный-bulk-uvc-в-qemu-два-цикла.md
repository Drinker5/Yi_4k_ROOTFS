## 11. Виртуальный bulk-UVC в QEMU: два цикла

На базе `a87335cab6ae46cabd32f31dcbebb92a6c32b45c` независимый verifier
лично провёл [`test-virtual-uvc.py`](../../tools/usb-webcam/test-virtual-uvc.py)
на временном host SHA `51F25C49…40c373` с прежним KO/initrd: QEMU TCG,
Debian, guest udev, без NIC/passthrough. Dual-cycle — 5/5; host/cycle/QEMU
`0/0/0`. На каждой фазе 26-byte Probe/Commit, STALL `-9`, три разных кадра;
адрес `2→3`, новый inode. Промежуточный fix был 3/5 с ENODEV; нынешний
перехват охватывает весь reconnect observer, не UVC requests. Инъекция ошибок
данных не проверена.

Отдельный стресс-прогон исполнителя: 2 vCPU, 24 plug/unplug и 4 reconfigure;
kernel Oops/WARN/deadlock не наблюдалось, активные IN отменились. Перекрытие
EP0 callbacks и KASAN не доказаны. Это не готовая прошивка; экран, Windows,
UAC, Files и Live не проверялись.

