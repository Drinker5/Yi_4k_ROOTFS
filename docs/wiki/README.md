# Wiki прошивки YI 4K: рабочий индекс

Область: Z16V13L, psolyca v1.10.52 и явно обозначенные производные.
Это начальная карта свидетельств, а не утверждение о полном разборе
прошивки. Разрешённый новый этап — офлайн-анализ и документация;
он не разрешает действия с камерой, картой или другими устройствами.
Прежние ограничения и исчерпанные допуски остаются в
[текущем состоянии](../current-state.md) и соответствующих опытах.

## Указатель

### USB и видео

- [Карта запуска Webcam](video/README.md), [FIFO](video/start-fifo.md) и [связь с сеансом](video/start-attribution.md).
- [Видеотракт и границы свидетельств 083–091](video-path.md).
- [Локальная очередь кадров UVC: producer и consumer](frame-queue.md).
- [Primary VideoEnc: LiveView методы и start/stop](encoder-control.md).
- [USB submit: ветви и границы результата](usb-submit.md) и [трасса](evidence/usb-submit-20261219.md).
- [UVC class: условная регистрация](uvc-class.md) и [свидетельство](evidence/uvc-class-20261219.md).
- [USB settings: меню, GUI index и отдельный selector writer](ui-settings.md).

### Сенсор и DSP

- [Sensor: таблица IMX377 и configure](sensor-isp.md).
- [DSP interface: ARM receive и раздельные события state/bitstream](dsp-messages.md).
- [DSP microcode: контейнер/loader и конкретный блокер формата/ISA](dsp-microcode.md).
- [Публичные DSP-источники: проверенные ссылки и границы применимости](dsp-public-sources.md).
- [Проверка OR1K-гипотезы по ucode: LE32 subset, vectors и ограничения](dsp-or1k-hypothesis.md).

### Архитектура, RTOS и загрузка

- [Матрица покрытия и пробелов](coverage.md).
- [Начальная карта RTOS](rtos-map.md) и
  [переданное свидетельство Ghidra MCP](evidence/rtos-map-initial.md).
- [Boot RTOS: условная цепочка](boot.md) и
  [статическое свидетельство](evidence/boot-startup-20261219.md).
- [BLD: отдельный Ghidra import и boot-path; triage остальных payload](bootloader.md).
- [BST: отдельный Ghidra import, RAM-copy и handoff](bootstrap.md).
- [ROMFS: каталог 69 ресурсов и strings.bin](romfs.md).
- [FW_UP: штатный lifecycle без разбора механизмов проверки пакета](updater.md)
  и [отдельное Ghidra-свидетельство](evidence/updater-20261219.md).
- [App_boot_Manager](app-boot-manager.md) и [evidence](evidence/app-boot-manager-20261219.md);
  [каталог библиотек](libraries.md) и [evidence](evidence/libraries-20261219.md).
- [Карта системы](system-map.md) и её
  [офлайн-протокол](evidence/system-map-offline-20261219.md).

### Linux, хранение и сеть

- [Модули Linux](linux-modules.md) и
  [измеренный manifest](evidence/linux-modules-20261219.md).
- [Linux userspace](linux-userspace.md), [команды и границы](evidence/linux-userspace-20261219.md)
  и [полный manifest 245 ELF](evidence/linux-userspace-manifest-20261219.csv).
- [Хранение / DCF](storage-dcf.md) и
  [статический контракт с независимой сверкой](evidence/storage-dcf-20261219.md).
- [Wi-Fi: задача, restart и командный RPC](network-live.md).
- [NetFifo RTOS: RPC create и identifier](netfifo-rpc.md);
  [Linux Live IPC в отдельном Ghidra-проекте](linux-live-ipc.md).
- [Каталог опытов](../experiments.md), [аппаратура](../hardware.md),
  [сборка](../build.md).

## Правила свидетельств

Полный анализ внутренних DSP uCode пока не завершён: известны контейнер и
ARM loader, но не подтверждены DSP ISA/сегменты/entrypoints.
[Конкретные недостающие сведения](dsp-microcode.md#что-препятствует-завершению-dsp-декомпиляции)
отделены от остальных открытых статических вопросов. По решению владельца
[проверены Google и публичные репозитории](dsp-public-sources.md):
найдены сведения о платформе и loader-аналогах, но не DSP ISA/module.
Этот результат не объявляется доказательством отсутствия документации.

Указывать точный файл, SHA-256 и вариант образа, базу адреса и метод:
статический анализ, модель с её подстановками, результат ПК или сообщение
владельца. Коммит фиксирует версию документов или инструментов, но не
доказывает байты на устройстве. Ссылаться на первичный отчёт и явно оставлять
неизвестные переходы; гипотезы и предлагаемые исправления не превращать в
наблюдения. Результат ограниченной модели не переносить на реальную камеру,
другой образ или непрерывный поток без отдельной проверки.

Завершение статического анализа и аппаратное подтверждение — разные цели.
Нельзя требовать наблюдения камеры для доказательства локальной инструкции,
но нельзя и подменять им неизвестные статические типы, переходы и протоколы.
Неизвестный runtime-исход фиксируется отдельно от ещё не разобранного кода.

На начало этапа передан HEAD `c45efeb8134984ac2278b53d944f5f2fd41eda0f`;
исторические HEAD в отчётах относятся к моменту этих отчётов. Файлы текущего
рабочего дерева могут отличаться от истории. Чтение файла с карты и сообщение
об установке не являются аппаратным readback внутренней памяти.

## Идентичность и адреса

| Объект | SHA-256 | Граница |
|---|---|---|
| Experimental RTOS | `523634af1198d5929cd7e5542fde6e5e95c16016d26789c72fd21ff56acae4c7` | Raw для [088](../experiments/088-experimental-uvc-producer.md), связь с контейнером и ошибка старой привязки — [087](../experiments/087-rtos-binding-correction.md). |
| Exact marked RTOS 2749r | `38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9` | [Независимый хеш локального файла](evidence/rtos-map-initial.md#независимая-read-only-сверка-локальных-файлов) совпал с metadata Ghidra; не аппаратный readback. |
| Контейнер 2749r | `b359b100831e3d888a87cd8afdbc333ab7eacd1404b8fc51a612c8f2c254a716` | [089](../experiments/089-install-2749r.md#контейнер-и-подготовка): проверен файл на карте, установку и маркировку сообщил владелец. |

В [083](../experiments/083-h264-queue.md) адреса — raw offsets при нулевой
базе. Для соответствующего отображения RTOS адрес в памяти получается как
`0xa0100000 + raw offset`: например, `0x133340 → 0xa0233340`. Абсолютные
указатели и глобальные адреса уже являются адресами, а не offsets: повторно
прибавлять базу нельзя. Эта формула не устанавливает совпадение кода разных
образов.

В проекте exact 2749r из [090](../experiments/090-video-diag-offline.md#exact-rtos-и-порядок-доступа)
metadata Ghidra `imageBase=0`, но сегмент отображён в
`0xa0100000–0xa0824f67`. Поэтому metadata imageBase не следует принимать
за начало отображённого сегмента или автоматически пересчитывать уже mapped
адреса. При каждом новом импорте нужно отдельно сверять карту и хеш.
