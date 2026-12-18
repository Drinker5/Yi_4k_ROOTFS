# 087. Исправление привязки RTOS контейнера 429728b6

Офлайн-сверка исправляет выводы [085](085-ghidra-rtos-container-binding.md)
и атрибуцию импорта [086](086-ghidra-installed-lrtos.md). Независимый
yi-verifier воспроизвёл сравнение; при подготовке этой записи результаты
дополнительно проверены чтением тех же локальных файлов. Камера не использовалась.

## Артефакты и результат

- Контейнер `F:\TEMP\opencode\YI-4K-Z16V13L-1.10.52-webcam-429728b6.experimental.bin`:
  59 188 220 байт, SHA-256
  `429728b662e8ef4b4c3b00fdd1e41bd705d28a5991ea394c827cab75e723b37b`.
- Срез контейнера с offset `0x67600` (423168), длина 7 491 432 байта:
  SHA-256 `523634af1198d5929cd7e5542fde6e5e95c16016d26789c72fd21ff56acae4c7`;
  побайтно равен `F:\TEMP\opencode\yi-rtos-523634af.experimental.a9s`.
- `F:\TEMP\opencode\yi-stock-fw-extract-e76327547efd4a2db71210b8a6bc2ed5\out\parts\_part_lrtos.a9s`:
  та же длина, SHA-256
  `c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141`;
  от среза отличается 3359 байтами.
- `F:\TEMP\opencode\yi-stock-fw-extract-e76327547efd4a2db71210b8a6bc2ed5\out\extract.log`
  указывает источник `/input/stock-v1.10.52.bin` и entry 4 `lrtos` с
  позицией 423168 и длиной 7 491 432. В журнале также есть предупреждение
  `Detection finished with unusual condition, verify files`.

Следовательно, исходная experimental Ghidra-программа из 085 соответствует
байтам среза записанного контейнера; импорт 086 и его экспорт относятся к
stock, а не к этому срезу. Успешное сообщение об обновлении и проверка файла
на карте не являются аппаратным readback: установку именно этих байтов во
внутреннюю память камеры не подтверждали. Причина тайм-аутов не найдена.

## Повтор сравнения

Команда только читает указанные файлы; Python 3, PowerShell:

```powershell
@'
import hashlib
from pathlib import Path
c = Path(r'F:\TEMP\opencode\YI-4K-Z16V13L-1.10.52-webcam-429728b6.experimental.bin').read_bytes()
r = Path(r'F:\TEMP\opencode\yi-rtos-523634af.experimental.a9s').read_bytes()
s = Path(r'F:\TEMP\opencode\yi-stock-fw-extract-e76327547efd4a2db71210b8a6bc2ed5\out\parts\_part_lrtos.a9s').read_bytes()
p = c[0x67600:0x67600 + 7491432]
for name, data in [('container', c), ('slice', p), ('raw', r), ('stock', s)]:
    print(name, len(data), hashlib.sha256(data).hexdigest())
print('slice_equals_raw', p == r, 'stock_length_equal', len(p) == len(s))
print('stock_diff_bytes', sum(a != b for a, b in zip(p, s)))
'@ | python -
Select-String -Path 'F:\TEMP\opencode\yi-stock-fw-extract-e76327547efd4a2db71210b8a6bc2ed5\out\extract.log' -Pattern 'stock-v1.10.52.bin|lrtos'
```
