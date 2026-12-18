# 085. Сверка открытого RTOS с установленным контейнером

> **Исправление:** итоговая привязка ниже ошибочна: `c1cde4bc…` извлечён
> из stock, а не из experimental-контейнера. Его срез совпадает с открытым
> experimental raw. Независимая сверка и границы — [087](087-rtos-binding-correction.md).
> Аппаратного readback установленных байтов не было.

Офлайн-проверка локальных артефактов. Рабочее дерево уже содержало чужие
изменения; они не затрагивались. Камера не использовалась.

## Артефакты и инструменты

- Контейнер: `F:\TEMP\opencode\YI-4K-Z16V13L-1.10.52-webcam-429728b6.experimental.bin`
  - размер 59,188,220 байт
  - SHA-256 `429728b662e8ef4b4c3b00fdd1e41bd705d28a5991ea394c827cab75e723b37b`
- Открытая в Ghidra программа / raw RTOS:
  `F:\TEMP\opencode\yi-rtos-523634af.experimental.a9s`
  - размер 7,491,432 байта
  - SHA-256 `523634af1198d5929cd7e5542fde6e5e95c16016d26789c72fd21ff56acae4c7`
- Контейнер распакован ранее локальным стендом
  `F:\TEMP\opencode\yi-stock-fw-extract-e76327547efd4a2db71210b8a6bc2ed5`
  командой `python3 /src/amba_fwpak_yi.py -vvv -x -f /input/stock-v1.10.52.bin -d /out/parts`.
  Журнал распаковки: `out\extract.log`, код выхода `out\exit.txt` = 0.
  Распаковщик отметил entry 4 как `lrtos`, позиция 423168, размер 7,491,432.
- Извлечённая секция:
  `F:\TEMP\opencode\yi-stock-fw-extract-e76327547efd4a2db71210b8a6bc2ed5\out\parts\_part_lrtos.a9s`
  SHA-256 `c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141`.
  Его размер совпадает с raw RTOS, хеш — нет.
- Контрольные суммы всех секций записаны в
  `...\out\stock-sections.sha256`; референсное сравнение секций — `out\reference-comparison.txt`.
  Это подтверждает извлечение и инвентаризацию контейнера, но не делает другой
  RTOS payload эквивалентным.
- Доступны PowerShell `Get-FileHash`, Python launcher, WSL и Docker CLI.
  Распаковщик и его runtime/output локально доступны в указанном стенде.
  `unsquashfs`/`mksquashfs` и Ghidra headless не обнаружены; для этой проверки
  не требовались. Проверка таблицы контейнера и SHA секций уже завершена.

## Повторяемые команды проверки

```powershell
Get-FileHash 'F:\TEMP\opencode\YI-4K-Z16V13L-1.10.52-webcam-429728b6.experimental.bin' -Algorithm SHA256
Get-FileHash 'F:\TEMP\opencode\yi-rtos-523634af.experimental.a9s' -Algorithm SHA256
Get-FileHash 'F:\TEMP\opencode\yi-stock-fw-extract-e76327547efd4a2db71210b8a6bc2ed5\out\parts\_part_lrtos.a9s' -Algorithm SHA256
Get-Content 'F:\TEMP\opencode\yi-stock-fw-extract-e76327547efd4a2db71210b8a6bc2ed5\out\reference-comparison.txt'
```

Для повторной распаковки в изолированном стенде (не перезаписывать
существующий `out\parts`):

```sh
python3 /src/amba_fwpak_yi.py -vvv -x -f /input/stock-v1.10.52.bin -d /out/recheck-parts
sha256sum /out/recheck-parts/_part_lrtos.a9s
```

## Итог

**НЕ СОВПАДАЕТ.** Установленный контейнер содержит `lrtos` секцию с хешем
`c1cde4bc…`, тогда как программа Ghidra и заявленный experimental RTOS имеют
хеш `523634af…`. Следовательно, эта открытая программа не является побайтно
извлечённой RTOS-секцией установленного контейнера. Это не вывод о неверной
упаковке: расхождение объяснимо разными уровнями/вариантами артефакта, но
связь именно experimental RTOS `523634af…` с контейнером `429728b6…`
полученной проверкой не подтверждена. Проверка остановлена на этом точном
результате; Ghidra следует открывать на извлечённом файле только при анализе
установленного комплекта, а не приписывать ему experimental raw.
