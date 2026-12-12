# 19з. Linux RPMsg до `S50service`

**Z16V13L, psolyca v1.10.52, рабочее дерево поверх `50f4242`.** На ARM/Unicorn
целевой Linux записал в общий vring полный RPMsg-кадр `0x401 → 0x400`,
а в обратном направлении разобрал кадр `0x400 → 0x401` и передал полезную
нагрузку callback. Стенд не вызывает регистрацию PHY, не загружает UDC/EHCI
и не монтирует `c:`. Это проверка достижимости транспорта на выделенных
путях ядра, а не наблюдение порядка запуска двух работающих ОС.

## Границы стенда

1. [Подготовка](../tools/usb-debug/reboot/test-rpmsg-linux.py#L223)
   исполняет целевые записи initcall `0x40549284`, `0x40549288`,
   `0x4054930c` и не вызывает PHY initcall `0x405492a8` → `0x4053bd2c`.
   Из записи платформы `c0_and_c1` (`0x40545954` → `0x40577000`,
   `pdata=0x405770f8`) берутся параметры IPC. `tambarella_rproc_probe`
   (`0x402f312c`) запрашивает IRQ 75 и 74; это не IRQ USB 4 и 73 из
   [целевого DTB](usb-deferred-linux.md#linux-первый-побочный-эффект-и-отказы).
   Стенд запрещает вход в PHY init/probe/restore и USB pinmux callback.
   Единственные разрешённые обращения к MMIO — чтение имитируемого таймера
   `0xe800b044` и запись в IPC `0xe001c04c/50`.
2. [Подъём транспорта](../tools/usb-debug/reboot/test-rpmsg-linux.py#L241):
   целевой генератор resource table (`0x402f32ec`) выдаёт два vring по
   1024 дескриптора, выравнивание `0x1000`, адреса `0xdc400000` и
   `0xdc40a000`. Целевой `virtio_rpmsg_probe` (`0x402f4034`) через
   `find_vqs` (`0x402f23b0`), IDR и `vring_new_virtqueue` формирует очереди
   и публикует 1024 RX-буфера по 2048 байт. Удалённое ядро,
   firmware discovery/start, связывание устройств ядром, выделение памяти,
   планирование workqueue и согласование virtio features не эмулируются.
   Стенд задаёт связи `rproc`/`virtio`, один CPU/задачу и feature NS, а
   после IRQ запускает поставленную в очередь целевую работу синхронно.
3. [Готовность канала](../tools/usb-debug/reboot/test-rpmsg-linux.py#L307):
   модельная сторона помещает 40-байтный `NS CREATE` на адрес `0x35`
   (формат как на [RTOS-стенде](usb-rpmsg-rtos.md#холодная-привязка)).
   Целевой RX вызывает `rpmsg_ns_cb` (`0x402f4918`), который создаёт объект
   канала с `src=RPMSG_ADDR_ANY` и `dst` из объявления. Стенд перехватывает
   публикацию устройства, подставляет тестовый драйвер и вызывает целевой
   probe (`0x402f3df8`); его `rpmsg_create_ept` (`0x402f345c`) реально
   выделяет endpoint через IDR. Для пары тестовый драйвер запрашивает
   `src=0x401`. Без явного адреса первый свободный динамический адрес на
   пустом стенде — `0x400`, не обязательно `0x401`. Имя тестового канала
   не означает наличие такого драйвера или сервиса в штатной прошивке.

| Направление | Минимальная наблюдаемая граница |
|---|---|
| Linux → peer | [`send`](../tools/usb-debug/reboot/test-rpmsg-linux.py#L344) вызывает целевой `rpmsg_send_offchannel_raw` (`0x402f3824`, `wait=false`). ARM-код собирает заголовок и копирует данные, `0x4023a748` публикует дескриптор и `avail.idx`. [`take_tx`](../tools/usb-debug/reboot/test-rpmsg-linux.py#L360) читает кадр **по дескриптору**, переводя его физический адрес через PPM (`0x40557710`, база `0x3c000000`), и записывает элемент `used`. На обычном пути `virtqueue_kick` (`0x40238f40`) → `0x402f21cc` → `0x402f2f30` пишет `12` в `0xe001c04c`. При `VRING_USED_F_NO_NOTIFY` кадр доступен и без этой записи. Возврат `0` и даже kick не означают, что другая ОС забрала кадр. |
| Peer → Linux | [`inject_frame`](../tools/usb-debug/reboot/test-rpmsg-linux.py#L381) заполняет опубликованный RX-буфер и пишет `used.idx` после элемента `used`. Затем IRQ 74 (`0x402f3058`, запись `10` в `0xe001c050`) и работа `0x402f2fe4` через `0x402f2228` и `vring_interrupt` вызывают `rpmsg_recv_done` (`0x402f44e8`). ARM-код забирает `used`, вызывает endpoint через `0x402f4654`, возвращает буфер в `avail` и пишет `13` в `0xe001c04c`. Ни пустой IRQ 74, ни один `used` без диспетчеризации, ни IRQ 75 (другая очередь в модели) не доставили payload. |

## Отказы и выводы

- До `NS CREATE` нет `rpmsg_device`, до bind нет готового прикладного
  endpoint; `-ENODEV` (`-19`) возвращает **обёртка**, а не Linux при передаче
  NULL. RX на отсутствующий
  endpoint не вызывает прикладной callback, хотя возвращает дескриптор.
  При существующем устройстве и `dst=RPMSG_ADDR_ANY` целевой TX возвращает
  `-EINVAL` (`-22`) без `avail` и kick.
- При 1024 непогашенных TX проверен настоящий путь исчерпания:
  `0x402f3748` пробует прочитать `used` (`0x40239138`), а TX без ожидания
  возвращает `-ENOMEM` (`-12`) без новой публикации. Одно завершение peer
  позволяет поставить следующий кадр, без перезапуска канала.
- [LinkCtrl](../tools/usb-debug/reboot/test-rpmsg-linux.py#L498):
  штатный `rpmsg_linkctrl_probe` (`0x40020414`) отправил 40 байт
  `имя[32] + dst + 0` на `rpdev->dst`. На том же исчерпанном кольце этот
  вызов дошёл до `schedule_timeout` с 1500 jiffies (`HZ=100`); стенд вернул
  `0` из планировщика, моделируя истечение таймаута, а не измеряя время.
  TX вернул `-512`, probe — `0`, новый дескриптор не появился.
  У самого LinkCtrl `wait=true` (`0x40020458/70`); `wait=false` относится
  к тестовой прикладной отправке, а не его регистрации. Ни возврат probe,
  ни NS-кадр не служат `READY` или подтверждением владения USB.
- **Init.** В целевой распаковке `inittab` запускает `rcS`, который идёт по
  `S??*`; штатный [`S50service:15–39`](../1.10.9/etc/init.d/S50service#L15)
  начинает AmbaFS и монтирует `c:`/`c:/dcim` до `ipcbind` и `util_svc`.
  Выбранные initcall ядра предшествуют PID 1; проверенный путь RPMsg не
  зависит от этих демонов, AmbaFS или PHY. Стенд не исполняет PID 1 и не
  доказывает, что в сборке RTOS успеет опубликовать NS, ресурс будет готов,
  а Linux примет первый кадр до монтирования. Нужен явный барьер для доступа
  к карте, включая [условный `sd_script.sh`](usb-early-linux.md#полная-загрузка-от-ядра-до-первого-чтения-файлов-с-карты),
  и проверка живого обмена в ветках старта. `S50service`, `boot_done`,
  hiber/RPC ACK этот барьер не предоставляют.
- **Поколение.** В заголовке TX `reserved` и `flags` равны нулю; RX
  маршрутизирует по `dst` и передаёт `src` callback. Последовательность
  `HELO(1) → HELO(2) → HELO(1)` и кадр от другого `src` доставились.
  Ни NS, ни vring/IRQ не подтверждают свежее общее поколение. Требуются
  независимый `live`, проверка прикладными сторонами и отдельное решение
  для холодного старта и [восстановления RAM/NAND](usb-early-linux.md#гибернация-какой-кусок-init-повторяется):
  возобновление может продолжить `rcS` уже после `S50service`, не повторяя
  ранний барьер. Эта проверка не выдаёт `GRANT` и не проверяет карту/USB.

## Воспроизведение

Из корня дерева в PowerShell. Python 3.12.3, Unicorn 2.1.4 ARM Cortex-A9.
Новый стенд требует только `unicorn`; для повторного прогона 19ж нужен также
`pyelftools`. Файлы `base-parts/_part_lnx.a9s` и `base-tree/etc/{inittab,init.d/rcS,init.d/S50service}`
проверяются по SHA-256 в стенде. Источник — `base-parts`/`base-tree`, не SDK.

```powershell
$env:PYTHONPATH = 'F:\TEMP\opencode\yi-handoff-19b-libs'
$stage = '\\wsl.localhost\Ubuntu-22.04\home\gleb\yi-build-stage2'
py -3 -B tools/usb-debug/reboot/test-rpmsg-linux.py $stage
py -3 -B tools/usb-debug/reboot/test-deferred-linux.py $stage
```

Результат **12/12**, предыдущий стенд PHY/UDC/DTB **15/15**. SHA-256
`test-rpmsg-linux.py` в `de1ab8f` (LF):
`40f2982052f2e26830f18550eabd7a549d804a1559b9e7e8bb24d48d945ae5da`.
Ничего не записывалось в образы или на карту; камера и USB не использовались.

### API Linux-половины

`LinuxRpmsg(stage)` создаёт независимый экземпляр. `open_channel` синтезирует
объявление и связку драйвера, поддерживается один канал на экземпляр;
`0x35` зарезервирован для NS. `send` и `receive` принимают ровно 16 байт.
`send(payload, buffer_available=False)` подменяет получение буфера только
на этот вызов; обычный `send(payload)` исполняет целевой код без подмены.
`take_tx()` возвращает полный RPMsg-кадр или `None` и отмечает буфер
завершённым, не поднимая IRQ TX; чтобы испытать исчерпание, не вызывать его.
`inject_frame(wire)` принимает полный RPMsg-кадр и возвращает список
`(src, payload)` только по выполненным прикладным callback. `receive(payload,
src=..., dst=...)` сам собирает заголовок с указанными или согласованными
адресами; `HEADER` — `Struct("<IIIHH")`. Для [парного стенда](usb-boot-link.md#парный-стенд-с-arm-транспортом)
добавлены приём `announcement` из RTOS и `reply_to_announcement()` для
ответа тестового драйвера через TX. Там же приведён актуальный SHA-256.

Отдельным Python-вызовом проверено подключение через `importlib`:

```powershell
@'
import importlib.util, struct, sys
spec = importlib.util.spec_from_file_location(
    "linux_rpmsg_bench", "tools/usb-debug/reboot/test-rpmsg-linux.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
b = m.LinuxRpmsg(sys.argv[1])
assert b.open_channel(peer=0x400, local=0x401) == 0x401
ready = struct.pack("<4s4sQ", b"YIB1", b"RDY!", 7)
assert b.send(ready) == 0
wire = b.take_tx()
assert wire == m.HEADER.pack(0x401, 0x400, 0, 16, 0) + ready
hello = struct.pack("<4s4sQ", b"YIB1", b"HELO", 7)
assert b.inject_frame(m.HEADER.pack(0x400, 0x401, 0, 16, 0) + hello) == [(0x400, hello)]
print(wire.hex(), "RX OK")
'@ | py -3 -B - $stage
```

Ожидаемо: `0104000000040000000000001000000059494231524459210700000000000000 RX OK`.
