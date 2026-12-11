# YID1 на Windows

## USB RNDIS

В режиме USB Ethernet вне Files и Live, с адресом ПК из `192.168.100.0/24` на адаптере YI:

```powershell
pwsh -NoProfile -File tools/usb-debug/host/check-camera.ps1
# Убедиться, что USB direct route: True и camera = 192.168.100.1.
py -3 -m pip install av==19.0.2
py -3 tools/usb-debug/host/usb_preview.py
```

Второй скрипт запускает видоискатель, декодирует 60 кадров в памяти, останавливает запущенный им видоискатель и закрывает сеанс. Запись на карту не запускает. Видео с камеры доступно по `rtsp://192.168.100.1/live` во время работы видоискателя.

### Карта по USB без Files

При прямом RNDIS, вне записи и Live, Python 3.11+ и PowerShell 7:

```powershell
py -3 -B tools/usb-debug/host/usb_card.py
py -3 -B tools/usb-debug/host/usb_card.py --backup "$private\snapshot-01"
```

`$private` — закрытый каталог на ПК, вне Git: в корне карты есть журналы с параметрами сети.
Снимок пишется в новый каталог. `card/` содержит доступные файлы, `manifest.json`
появляется только после сравнения SHA-256 локальных файлов с двумя чтениями карты.
При ошибке не считать оставшиеся файлы проверенными. `1282` может пропускать каталоги,
поэтому дерево DCIM дополнительно сверяется с HTTP. Напрямую просмотреть медиа
в браузере можно по `http://192.168.100.1/DCIM/`. Снимок API не доказывает
отсутствие скрытых файлов, не заменяет полную сверку перед установкой автозапуска.
Ограничения: простые ASCII-имена, файлы от 1 байта до 2 ГиБ не включительно.

`--roundtrip` проверяет запись: создаёт один случайно названный `yi-data-*.txt`
в корне, считывает, сверяет SHA‑256, удаляет только его и сравнивает список
с исходным. При потере подтверждения просмотреть список, не повторять запись
автоматически. Без ключей клиент только читает список. Отдельная проверка
ошибок без камеры: `py -3 -B tools/usb-debug/host/test-usb-card.py -v`.

### Пакет управления

После проверки прямого маршрута, вне Live:

```powershell
$h = 'tools/usb-debug/host'
py -3 -B "$h/test-usb-batch.py" -b  # имитация обрывов без камеры
py -3 -B "$h/usb_batch.py"          # только чтение показателей
```

Для аппаратной пробы со снятой заглушкой, в состоянии `idle` и со свободным местом:

```powershell
py -3 -B "$h/usb_preview.py" --snapshots "F:\TEMP\opencode\yi-scene-01"
py -3 -B "$h/usb_batch.py" --iso 400 --ev=-0.5 --wb 5500k --photo --record 3
```

При просмотре смените сцену в течение двух секунд. Сравните `frame-1.png` и `frame-60.png` в новом каталоге. Вторая команда оставляет фото и видео на карте. Параметры `iq_video_*` относятся к видео; клиент проверяет их чтением и при выходе пытается вернуть исходные значения в обратном порядке. После потери ответа повторяется только чтение. При ошибке сверить `app_status` и исходные настройки с выводом, прежде чем запускать пакет снова. `rval=-13` не является показанием датчика.

Перед первой записью клиент запрашивает допустимые значения (9) для всех изменений и возврата. В проверенном режиме 4K30 доступны ISO `auto`, `400`, `800`, `1600`, `3200`, `6400`.

### Веб-камера Windows через RNDIS

Нужен установленный драйвер OBS Virtual Camera. Оставьте виртуальную камеру в самом OBS выключенной. После `USB direct route: True`, при `app_status=idle`:

```powershell
py -3 -m pip install av==19.0.2 numpy==2.5.5 pyvirtualcam==0.15.0
py -3 -B tools/usb-debug/host/usb_webcam.py
```

Выберите **OBS Virtual Camera** в приложении видеосвязи. Остановка — Ctrl+C, ограниченный сеанс — `--seconds 35`. Скрипт передаёт видео по RTSP/TCP, не пишет кадры на диск. Штатный `/live` в опыте 11 не содержал аудиодорожки. Для проверки в другом окне запустите `py -3 -B tools/usb-debug/host/check-webcam.py` и смените сцену в течение трёх секунд. Среднее изменение блоков — ориентир, не замена визуальной проверке.

### Live через USB с аудиодорожкой

Проверено при активном RNDIS и включённом Wi-Fi камеры. Для ПК `192.168.100.7` локальный `E:\Devices\yi-camera\usb-live-qr.html` позволяет выбрать 720p или 1080p. После запуска MediaMTX и сканирования через Live убедитесь в направлении входящего соединения: камера `192.168.100.1` → адрес ПК на RNDIS. Если адрес ПК сменился, потребуется новый QR.

```powershell
Get-NetTCPConnection -LocalPort 1935 -State Established | Select-Object RemoteAddress,LocalAddress
py -3 -B tools/usb-debug/host/check-live.py
py -3 -B tools/usb-debug/host/usb_webcam.py --live
```

Для просмотра со звуком в VLC: Ctrl+N → `rtsp://127.0.0.1:8554/live/camera`. Мост `--live` передаёт только видео в OBS Virtual Camera; Ctrl+C закрывает мост, сам Live остановите на камере.

### Управление Live без QR — стенд

`py -3 -B tools/usb-debug/host/usb_live.py status` проверяет RNDIS, адрес `192.168.100.7`,
слушатель MediaMTX и входящий RTMP. Если соединения нет, читает `app_status` и
`streaming_status`. При активном RTMP не занимает API 7878.

Действия `start` и `stop` с `--keys <каталог>` предназначены только для
экспериментальной сборки `--live` и отдельного комплекта с `operator-ed25519`
и `known_hosts`. На камере эта сборка не установлена. Команды SSH `live-start`
и `live-stop` работают отдельно от `yid1`: обычный `stop` YID1 закрывает SSH,
а не эфир. Один цикл с фиксированным назначением `192.168.100.7:1935/live/camera`,
1080p, rate 3. Сеанс SSH должен оставаться доступен до остановки.

Успех запуска требует появления RTMP и декодирования обеих дорожек через
`check-live.py` (нужны PyAV и numpy). Для подтверждения остановки требуется
исчезновение RTMP при рабочем маршруте и слушателе и возврат `idle/off` по API.
При неоднозначном результате нет автоматического повтора. Существующий QR-эфир
не считается принадлежащим прототипу. [Границы проверки](../../../docs/experiments.md).

## Диагностика YID1

Из корня репозитория в PowerShell 5.1 или 7. Стенд не открывает COM, не устанавливает драйвер и не требует камеры:

```powershell
$h = '.\tools\usb-debug\host'
$run = Join-Path $env:TEMP ('yid-' + [guid]::NewGuid().ToString('N'))
& "$h\test-host.ps1" -Results $run
Get-Content "$run\session.jsonl" | ConvertFrom-Json | Where-Object event -eq ok |
    Format-Table command,id,responseId,payload
```

Это **один** сеанс CLI `ping → status → stop` с ответами `pong`, `kernel=bench;modules=none`, `stopping` из имитатора. В тесте в поток добавляются старые, слишком длинные и не-ASCII строки. Отдельные запуски на том же имени канала проверяют неизвестную команду, истечение общего срока на фоне потока чужих ответов, закрытие в середине ответа и повторное подключение. Клиент не повторяет команды автоматически (при потере ответа результат `stop` неизвестен).

**Интерфейс для сквозного стенда:** поднять локальный сервер именованного канала `\\.\pipe\yid-test-arm` (байтовый, duplex, один экземпляр); реле должно пересылать байты канала в диагностический PTY и обратно без эха, преобразования строк и диагностических сообщений в этом потоке. Пример создания сервера: `[IO.Pipes.NamedPipeServerStream]::new('yid-test-arm',[IO.Pipes.PipeDirection]::InOut)` и `.WaitForConnection()`; после EOF закрыть канал. Клиент не запускает процессы на другой стороне. Команда из другой PowerShell:

```powershell
& .\tools\usb-debug\host\yid-client.ps1 -TestPipe yid-test-arm -Command ping,status,stop -TimeoutMs 3000 -OutFile .\arm-session.jsonl
$LASTEXITCODE
```

**SSH на изолированном стенде (без COM).** Нужен штатный Windows OpenSSH Client.
Получите публичный ключ **сервера** из доверенного источника вне SSH-соединения.
В отдельном локальном `known_hosts` оставьте только его закреплённый открытый ключ
(или ключи того же узла), обычный ASCII/UTF-8, без wildcard/CA/hashed-host:
`[127.0.0.1]:22222 ssh-ed25519 <base64 открытого ключа>`. Для порта 22
вместо `[IPv4]:порт` используется просто `IPv4`. Не доверяйте непроверенному
`ssh-keyscan`. `-IdentityFile` — другой файл, закрытый ключ **клиента** для
неинтерактивной аутентификации. Храните его вне репозитория с закрытыми ACL.

```powershell
# Из PowerShell; адрес loopback — пример для локального стенда.
& "$h\yid-client.ps1" -SshAddress 127.0.0.1 -SshPort 22222 `
    -IdentityFile $key -KnownHostsFile $pins -Command ping,status,stop `
    -TimeoutMs 5000 -OutFile .\ssh-session.jsonl
$LASTEXITCODE
& "$h\test-ssh-host.ps1" -Results "$run-ssh"
```

Для тестовой Wi-Fi сети явно укажите её адрес узла IPv4; порт по умолчанию —
22222. Локальный `System32\OpenSSH\ssh.exe` (через `Sysnative` для WOW64)
запускается напрямую, без пользовательского конфига, shell, PTY, агента,
proxy или forwarding. Пользователь `root` и единственная удалённая команда
`yid1` фиксированы; `-Command` задаёт только кадры протокола через stdin.
Один процесс на сеанс. Его stderr отбрасывается отдельно, stdout проходит
общую проверку YID1; ошибка соединения, проверки ключа или аутентификации
обычно проявляется как EOF (`transport-error`), а не как ответ устройства.
Общий срок первого запроса включает SSH handshake; при завершении серии либо
ошибке клиент закрывает процесс. Loopback-тест не проверяет прошивку или
доступность канала при переключении USB: он проверяет параметры штатного
OpenSSH через `-G`, молчащий TCP-узел, закрытие соединения и отказ до запуска.

Для SSH `stop` совпавший `OK … stopping` записывается как промежуточный
`stop-ack`. Только нормальный выход SSH с кодом 0 до исходного срока даёт
`ok` с `stopConfirmed:true`. Ненулевой выход — `transport-error` (код клиента 4,
`sshExitCode` в журнале); исчерпанный срок — `timeout` (3). В обоих случаях
после ACK терминальная запись содержит `stopAck:true, stopConfirmed:false`.
Это проверка статуса удалённого обработчика, а не аппаратного состояния камеры.

Focused-тест с одноразовыми ключами и SSH-сервером только на `127.0.0.1`
(Python и AsyncSSH нужны **только тесту**, не клиенту):

```powershell
py -m venv "$run-venv"
$py = "$run-venv\Scripts\python.exe"
& $py -m pip install asyncssh==2.22.0
& $py "$h\test-ssh-stop.py" --shell powershell
& $py "$h\test-ssh-stop.py" --shell pwsh
```

**PnP до и после будущей допущенной пробы** (только чтение; полные InstanceId оставить локально, перед публикацией удалить серийные номера):

```powershell
$h = '.\tools\usb-debug\host'
& "$h\get-yid-pnp.ps1" | Out-File .\before.json -Encoding utf8 -NoClobber
# После подключения, только при отдельном допуске:
& "$h\get-yid-pnp.ps1" | Out-File .\after.json -Encoding utf8 -NoClobber
$before = Get-Content .\before.json -Raw | ConvertFrom-Json
$after = Get-Content .\after.json -Raw | ConvertFrom-Json
$after.devices | Where-Object { $_.instanceId -notin $before.devices.instanceId -or $_.class -eq 'Ports' } |
    Format-List instanceId,hardwareIds,compatibleIds,status,problemCode,portName,service,inf,provider,version
$after.serialPorts
```

Снимок охватывает все присутствующие `USB\*` и класс `Ports`, не только ожидаемый VID/PID. Нет идентифицированного порта камеры — сохранить снимок, **не подбирать COM и не менять драйвер**. На этом ПК 2026-12-11 07:11:54 UTC присутствовали 16 узлов выборки, класс Ports — 0, имён COM — 0, `USB\VID_0525&PID_A4A7*` — 0. Это исходное состояние без аппаратной пробы, а не проверка драйвера YI.

**Только для будущего допущенного пробного сеанса**, после ручного сопоставления устройства с PnP. `$port` — конкретное имя из снимка, не автоматический выбор первого COM:

```powershell
$port = Read-Host 'Подтверждённый COM камеры'
& "$h\yid-client.ps1" -Port $port -Command ping,status,stop -TimeoutMs 3000 -OutFile .\camera-session.jsonl
$LASTEXITCODE
```

Параметр `-Command` — массив: примеры запускаются **внутри** PowerShell, а не как список через `powershell.exe -File` из cmd. Захват создаётся исключительно новым файлом на ПК до открытия транспорта; данные в JSONL сбрасываются после каждой записи. `attempt` — начало попытки, а не доказательство доставки; `stale` — чужой ID; `ok` — текущий ID. При первом терминальном отказе серия останавливается. Коды клиента: `0` успех, `2` `unknown-command` или другой `device-error` (см. `code`), `3` `timeout`, `4` `transport-error` (в т.ч. порт не открылся, EOF). Ошибка аргументов/файла — ошибка PowerShell до обмена. Предел относится к каждой операции запрос/ответ, включая первое открытие, а не к загрузке PowerShell, компиляции типа или диску. Молчание драйвера до дедлайна — тайм-аут, только наблюдаемые EOF/ошибка транспорта считаются обрывом. После обрыва открыть новый сеанс с новым файлом.
