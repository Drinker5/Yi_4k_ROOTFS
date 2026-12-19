# ROMFS: каталог и strings.bin

## Идентичность

Источник read-only Ghidra/raw-разбора:
`ses_d71f9cb07ffeOyV618B1iIQAqc`.
Локальный `_part_romfs.a9s` из сохранённого marked-контейнера:
12943360 байт, SHA-256
`1d29bda9567c7f931e8b5d23bdc43f96479f4d5d46a84e4c4156a3b387c576f1`.
RTOS reader изучался в exact marked raw
`38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`,
ARM LE v7, mapped `a0100000–a0824f67`.
Это локальные файлы и статический reader, не содержимое работающей камеры.

## Доказанный layout каталога

Header word `+4=0x45`: 69 записей. Таблица начинается по offset 8,
stride записи `0x4c`:

| Поле | Формат |
|---|---|
| `+00..+3f` | NUL-terminated имя; все 69 в этом образе ASCII |
| `+40` | LE32 payload size |
| `+44` | LE32 payload offset от начала ROMFS |
| `+48` | LE32, семантика не установлена |

Header word `+0` не классифицирован.
Первая запись `bitmaps_us.bin`: size `0x10192f`, offset `0xa000`,
field48 `0x1b4b7a8d`. Начало raw:
`8a32fc66 45000000 6269746d6170735f`.

Полный [CSV 69 ресурсов](evidence/romfs-resources-20261219.csv)
сохранён агентом. Координатор независимо разобрал raw через
`struct.unpack_from('<III',raw,8+i*0x4c+0x40)` и сравнил
каждую CSV-строку, имя, size, offset, field48:

```text
ROMFS_ROWS 69 UNIQUE 69 FIELD_MISMATCHES 0 BOUNDS_OVERLAPS 0
CSV_SHA256 f106596581fb5d88a4253fdf7cea9936b47646714247777c98ebd026b3380440
```

Для всех записей непустые имена/размеры, payload внутри образа,
payload offsets кратны `0x800`; это свойство данной сборки.
Конец каталога `0x1484`, первый payload `0xa000`, последний конец
`0xc57800`, размер файла `0xc58000`. Payload не пересекаются,
промежутки и padding семантически не разобраны.

## RTOS reader подтверждает поля

Таблица `a062ad30/a062ad34` содержит reader-указатели
`a048439c/a04844fc`. Эти участки не оформлены функциями Ghidra;
агент использовал raw ARM objdump, не создавая функций:

```text
a04843cc ldr r7,[r4,4]      ; count
a04843d0 add r4,r4,8        ; первая запись
a04843f4 add r4,r4,0x4c     ; следующая
a0484420 ldr r0,[r4,0x40]   ; найденный размер
a04845c4 ldr r3,[r6,0x40]
a04845dc ldr r0,[r6,0x44]
a04845e4 add r0,r4,r0       ; offset относительно образа
```

Это независимая от предположений parser опора на reader.
Загрузка конкретного ROMFS в runtime RAM этим срезом не прослежена.

## strings.bin и указатель backend

CSV index 10: entry `0x300`, payload `0x8aa800`, size `0x123f8`,
конец `0x8bcbf8`, field48 `0x53f50d51`.

Строка имени `a055a3a8`, xrefs `a01820f8/a0182114` в `a0181ed0`;
`a018211c → a0201348` сохраняет имя в `a13c3e28`.
`a0200b1c → a01ff2d0` и `a01ff434` используют сохранённое имя.
Existence wrapper `a04839c0`, read wrapper `a0483a10` проверяют
ненулевые callback-поля backend; index 0 указывает на readers выше.

`a01ff34c` читает первые `0x20` байт,
`a01ff350/a01ff354` извлекают LE16 `+6/+8`.
В данном ресурсе объявлены 4 языка и 844 сообщения (`0x34c`).
Количество языков не доказывает полноту четырёх языковых таблиц.

### Проверенный raw-разбор первого языка

Header начинается `56340001 20000400 4c030000`.
С `+0x20`: четыре LE32 размера, затем четыре LE32 offsets:

```text
sizes   = (34814, 26358, 2, 2)
offsets = (64, 38254, 67988, 71366)
```

Для первого языка base `0x40`; таблица содержит 844 LE32 offsets.
Данные начинаются в resource-relative `0x40+844*4=0xd70`.
**String offset прибавляется к data base, не к language base**:

```text
ID 0x16a: offset 0x4c10, resource position 0x5980 → USB: Mass storage
ID 0x170: offset 0x4cb8, resource position 0x5a28 → USB: USB UVC
```

Координатор независимо получил эти UTF-16LE строки из raw.
Строка UVC в ресурсах не доказывает показа, видимости или доступности
пункта; см. [UI settings](ui-settings.md).
Reader offset-basis подтверждён последующим разбором ниже; fallback
остаётся ограниченным неизвестным. Семантика первых четырёх байт и
других ресурсов не присваивается.

## Воспроизведение

Ghidra `get_program_info`; xrefs `a055a3a8`;
decompile `a0181ed0`, `a0201348`, `a0200b1c`, `a01ff2d0`,
`a01ff434`, `a04839c0`, `a0483a10`;
`read_memory(a062ad30,32)`.
Для reader: objdump `-b binary -m arm --adjust-vma=0xa0100000`,
диапазоны `a048439c–a0484430` и `a0484598–a04845e8`.
Raw CSV-проверка: header count, записи с `8+i*0x4c`,
имя `[:0x40]`, три LE32 с `+0x40`, bounds/sorted non-overlap.
Код ARM не исполнялся; распаковка ресурсов и анализ защит не проводились.

## Уточнение reader и placeholders языков

Последующий Ghidra-разбор подтвердил offset basis в `a01ff434`:
`a01ff5a8` читает `message_count*4` offsets с `language_offset`;
`a01ff744` формирует `language_offset+message_count*4`;
`a01ff77c` читает с этой позиции `language_size` байт данных.
На `a01ff634–a01ff63c` к базе данных прибавляется string offset.
Значит проверенный raw-разбор первого языка соответствует reader.

Координатор отдельно прочитал все offset-таблицы:

| Language index | Таблица | Data base | Data bytes | Слов `0xffffffff` |
|---:|---|---|---:|---:|
| 0 | `0x40` | `0xd70` | 34814 | 0 |
| 1 | `0x956e` | `0xa29e` | 26358 | 3 |
| 2 | `0x10994` | `0x116c4` | 2 | 844 |
| 3 | `0x116c6` | `0x123f6` | 2 | 844 |

У последних двух data — `00 00`; проверка raw:
**PLACEHOLDER_LANGUAGES_RAW_PASS 2**.
Header count 4 не следует описывать как четыре полных перевода.
Назначение placeholder и итоговое отображение не выведены из сырого слова.

В исследованном reader и цепи
`a0200350 → a01ffb20 → a01ff834` переключение на язык 0/1
не найдено. Это ограниченный отрицательный результат, не доказательство
отсутствия fallback во всех UI-слоях или наблюдаемого результата на экране.
Для ID/языка используются сохранённые header counts; это не подтверждает
содержимое каждого ресурса и всех отображающих callbacks.

Чтение backend по найденным вызовам:
`a0483a10(0,1,name,file_offset,length,destination,5000)`.
Это статический ABI, единицы 5000 не устанавливаются.
Repro дополнения: decompile `a01ff434`, `a01ff2d0`,
`a0200b1c`, `a0200350`, `a01ffb20`, `a01ff834`;
disassemble `a01ff434` offsets 90/180, limits 110/60;
`read_memory(a062ad30,32)`. Raw: извлечь payload strings.bin,
прочитать header counts, массивы с `+0x20` и по каждому language offset
ровно 844 LE32. Полное содержимое других ресурсов не анализировалось.
