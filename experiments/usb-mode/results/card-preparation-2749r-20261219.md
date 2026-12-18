# Подготовка карты Build 2749r — запись и повторное чтение

## Результат

Первоначально `K:\firmware.bin` не создавался из-за отсутствия доступного
нового допуска. После поступления `camera-admission-2749r-20261219.md` с
вердиктом «Допущен к указанной пробе» подготовка продолжена. Владелец
сообщил о новом допуске `yi-camera-review` для точного `b359b100…`, разрешил
штатную установку и одну пробу H.264 до 12 секунд, подтвердил ручной Build и
принял риск негарантированного восстановления. Предварительная проверка
возврата исключена владельцем. Эта задача ограничена подготовкой карты.

**Исторический блокер, закрыт новым допуском:** в доступных результатах не был найден свежий вердикт
ревью для точного комплекта и сценария. Единственный доступный файл review
для этого образа,
`camera-review-bf4b00466ae549e1941460cf9144ce89-20261219.md`, содержит
`BLOCKED for physical trial`. Это может быть прежний вердикт, заменённый новым,
но установить его замену без нового документа невозможно. `docs/testing.md`
требует записанного независимого вердикта до копирования. Нужен путь или текст
свежего вердикта с точным SHA, сценарием и оставшимися условиями. Старый
`BLOCKED` сам по себе не доказывает, что пользователь ошибся относительно
нового ревью; отсутствие доступного нового документа — пробел подтверждения.

## Запись после закрытия блокера

Повторно проверены источник размером 59 188 220 и SHA-256
`b359b100831e3d888a87cd8afdbc333ab7eacd1404b8fc51a612c8f2c254a716`,
а также совпадение volume UniqueId, volume serial, USB disk serial, disk и
partition с предыдущим снимком K:. Проверены removable, USB, exFAT, доступность
записи и свободное место. Полные идентификаторы не публикуются.

Повторный осмотр корня с `-Force`: 18 записей; `firmware.bin`,
`firmware_force.bin`, `autoexec.ash`, `bootcmd.sh` отсутствовали.
Создан только `K:\firmware.bin` через `FileMode.CreateNew`, без перезаписи,
с `FileOptions.WriteThrough` и `Flush(true)`. После закрытия файла с карты
повторно считаны размер 59 188 220 и SHA-256
`b359b100831e3d888a87cd8afdbc333ab7eacd1404b8fc51a612c8f2c254a716`.
Идентичность volume/disk совпала до и после записи и после readback;
`firmware_force.bin`, `autoexec.ash`, `bootcmd.sh` после записи отсутствуют.
Другие файлы не удалялись и не перезаписывались. Карта не извлекалась,
камера не управлялась; обновление и H.264-проба не запускались.

Ключевые операции: проверка `Get-Volume`, `Get-Partition | Get-Disk`,
`Win32_LogicalDisk`, `Get-ChildItem -Force`; чтение исходного SHA-256 через
открытый для чтения `FileStream`; `FileStream(... CreateNew, WriteThrough)`,
`CopyTo`, `Flush(true)`; повторные `Get-Item` и `Get-FileHash` на
`K:\firmware.bin`.

## Первоначальные читающие проверки

- Изучены `docs/testing.md`, `docs/recovery.md`,
  `tools/usb-debug/host/README.md` и опыт `082`.
- Источник `Z:\opencode\yi-localbusy-v2-2749r-20261219-r4.experimental.bin`:
  59 188 220 байт, SHA-256
  `b359b100831e3d888a87cd8afdbc333ab7eacd1404b8fc51a612c8f2c254a716`.
- Windows показала `K:` как **Removable**, exFAT, размер тома 62 533 926 912
  байт, свободно 62 511 513 600 байт, том без метки, health Healthy.
  Partition 1 на USB disk 6, `Mass Storage Device`, MBR, writable.
  Полные идентификаторы не публикуются в репозитории; совпадение устройства
  при последующей записи были перепроверены до и после записи.
- В корне, включая скрытые файлы, не обнаружены `firmware.bin`,
  `firmware_force.bin`, `autoexec.ash`, `bootcmd.sh`. Присутствуют каталоги
  и файлы пользователя, включая отключённые REC-файлы, журналы и конфигурацию;
  их не читали по содержимому, не меняли и не удаляли.

Команды проверки:

```powershell
Get-Item -LiteralPath 'Z:\opencode\yi-localbusy-v2-2749r-20261219-r4.experimental.bin' | Select-Object FullName,Length
Get-FileHash -LiteralPath 'Z:\opencode\yi-localbusy-v2-2749r-20261219-r4.experimental.bin' -Algorithm SHA256
Get-Volume -DriveLetter K
Get-Partition -DriveLetter K | Get-Disk
Get-CimInstance Win32_LogicalDisk -Filter "DeviceID='K:'"
Get-ChildItem -LiteralPath 'K:\' -Force -ErrorAction Stop
```

Это снимок на момент проверки, не гарантия неизменности устройства или
содержимого в будущем. Не использовались форматирование, извлечение,
перезагрузка, autoexec, firmware_force или управление камерой.
