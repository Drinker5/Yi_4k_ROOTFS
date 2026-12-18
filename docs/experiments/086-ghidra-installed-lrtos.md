# 086. Отдельная Ghidra-программа для установленного RTOS

> **Исправление:** импортирован stock `c1cde4bc…`, не payload контейнера
> `429728b6…`; название проекта и утверждения о родительском контейнере и
> установленном RTOS ниже ошибочны. Экспорт относится к stock, не доказывает
> поведение experimental. Сверка — [087](087-rtos-binding-correction.md).

Продолжение [085](085-ghidra-rtos-container-binding.md). Работа офлайн; камера
не использовалась. Ghidra MCP предоставляет только чтение уже открытой
программы, поэтому experimental программу/backend не переключали и не меняли.

## Установленные инструменты и исходные артефакты

- Ghidra `12.2_PUBLIC`: `E:\Soft\ghidra_12.2_PUBLIC`
- Headless: `E:\Soft\ghidra_12.2_PUBLIC\support\analyzeHeadless.bat`
  (наличие и `--help` проверены). Java: Temurin
  `E:\Program Files\Eclipse Adoptium\jdk-25.0.5.8-hotspot\bin\java.exe`.
- Извлечённый точный payload:
  `F:\TEMP\opencode\yi-stock-fw-extract-e76327547efd4a2db71210b8a6bc2ed5\out\parts\_part_lrtos.a9s`,
  7,491,432 байт, SHA-256
  `c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141`.
- Родительский контейнер:
  `F:\TEMP\opencode\YI-4K-Z16V13L-1.10.52-webcam-429728b6.experimental.bin`,
  59,188,220 байт, SHA-256
  `429728b662e8ef4b4c3b00fdd1e41bd705d28a5991ea394c827cab75e723b37b`.
- Ранее открытый experimental raw:
  `F:\TEMP\opencode\yi-rtos-523634af.experimental.a9s`, 7,491,432 байт,
  SHA-256 `523634af1198d5929cd7e5542fde6e5e95c16016d26789c72fd21ff56acae4c7`.
  Он не редактировался.

Верифицируемые метаданные: распаковщик в
`...\out\extract.log` указывает `lrtos`, entry 4, offset 423168, length
7,491,432; CRC entry и cumulative CRC совпали. Заголовок
`...\out\parts\_part_lrtos.a9h` задаёт `mem_addr=00100000`,
`version=256.0`, `build_date=2018-06-22`. Поэтому импортирован как ARM
little-endian 32-bit v7; база `0x00100000` взята из заголовка, не угадана.
Архитектура подтверждается также ARM-кодом секции и языком ARM v7
`E:\Soft\ghidra_12.2_PUBLIC\Ghidra\Processors\ARM\data\languages\ARM.ldefs`.

## Выполненный импорт

Проект создан отдельно в `Z:\opencode\yi-ghidra-lrtos-c1cde4bc`:

```powershell
& 'E:\Soft\ghidra_12.2_PUBLIC\support\analyzeHeadless.bat' `
  'Z:\opencode\yi-ghidra-lrtos-c1cde4bc' 'installed-lrtos-c1cde4bc' `
  -import 'F:\TEMP\opencode\yi-stock-fw-extract-e76327547efd4a2db71210b8a6bc2ed5\out\parts\_part_lrtos.a9s' `
  -processor 'ARM:LE:32:v7' -loader BinaryLoader -loader-baseAddr 0x00100000 `
  -loader-applyLabels false -analysisTimeoutPerFile 1800 `
  -log 'Z:\opencode\yi-ghidra-lrtos-c1cde4bc\import.log' `
  -scriptlog 'Z:\opencode\yi-ghidra-lrtos-c1cde4bc\script.log' -overwrite -p
```

Фактический exit code 0; `headless.stdout.log` сообщает `Analysis succeeded`,
`Save succeeded` и `Import succeeded`. Проверенный проект:
`Z:\opencode\yi-ghidra-lrtos-c1cde4bc\installed-lrtos-c1cde4bc.gpr`
и каталог `installed-lrtos-c1cde4bc.rep`.

## Экспорт видео/UVC свидетельств

Backend переключить нельзя в рамках read-only MCP. Вместо этого выполнен
headless read-only экспорт `ExportVideoEvidence.java` в
`Z:\opencode\yi-ghidra-lrtos-c1cde4bc\video-evidence.txt`, используя адреса
из записей 083/084. Скрипт подтверждает в программе `ARM:LE:32:v7`,
compiler `default`, image base `00000000`, RAM-блок
`00100000-00824f67`; инструкции ниже представлены в адресном пространстве
секционной базы 0x00100000. В частности, установлено:

- `0x00233364` (смещение raw `0x00133364`) содержит `cmp r3,#0x6`,
  затем subtype 6 уходит на ветку `0x002333b8`; другая ветвь строит
  `0xe2001005` и вызывает `0x001e6598`.
- `0x001e6598` переходит на `0x001e653c`; та вызывает
  `0x003bc5c4`. На `0x001e5da4` виден путь отправки через `0x003bc598`.
- Извлечены инструкции, data/code xrefs для перечисленных адресов, а также
  строки с `video`/`queue`/`UVC` и ссылки на них. Экспорт является
  воспроизводимым свидетельством для анализа, не переключением MCP GUI.

Повтор экспорта:

```powershell
& 'E:\Soft\ghidra_12.2_PUBLIC\support\analyzeHeadless.bat' `
  'Z:\opencode\yi-ghidra-lrtos-c1cde4bc' 'installed-lrtos-c1cde4bc' `
  -process '_part_lrtos.a9s' -noanalysis `
  -scriptPath 'Z:\opencode\yi-ghidra-lrtos-c1cde4bc' `
  -postScript ExportVideoEvidence.java `
  'Z:\opencode\yi-ghidra-lrtos-c1cde4bc\video-evidence.txt'
```

Журналы команд, включая полные логи импорта и экспорта, сохранены рядом:
`headless.stdout.log`, `import.log`, `script.log`, `export.stdout.log`,
`export.log`, `export-script.log`, `exit.txt`, `export-exit.txt`.
Экспорт завершился `EXPORT_EXIT=0`.

SHA-256 ключевых входов/результата:

| Файл | SHA-256 |
|---|---|
| `...\out\parts\_part_lrtos.a9s` | `c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141` |
| `F:\TEMP\opencode\YI-4K-Z16V13L-1.10.52-webcam-429728b6.experimental.bin` | `429728b662e8ef4b4c3b00fdd1e41bd705d28a5991ea394c827cab75e723b37b` |
| `F:\TEMP\opencode\yi-rtos-523634af.experimental.a9s` | `523634af1198d5929cd7e5542fde6e5e95c16016d26789c72fd21ff56acae4c7` |
| `video-evidence.txt` | `1ce722932843ec61bb2c350dd4d1e8b36692fb002d04c8e174a9d33af295c66e` |
| `ExportVideoEvidence.java` | `7d8ac5ce85fe99d2c152dc8125db8c0e9f5aac50fd97f82d6e00db2509292ada` |

Итог: headless Ghidra и корректные metadata/base доступны; отдельный проект
успешно импортирован и проанализирован. Дальнейший разбор можно делать по
экспорту, не подменяя содержимое открытой experimental программы. Чужие dirty
файлы проекта не затрагивались.
