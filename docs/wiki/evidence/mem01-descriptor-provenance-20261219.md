# MEM-01: provenance трёхсловного descriptor (2026-12-19)

## Результат и границы

**PARTIAL.** Авторский выбранный статический путь уточняет формирование
трёх LE-слов перед enqueue после threshold wait. Это не доказательство
копирования payload, семантики address/size, DSP reuse или retention.
Consumer не классифицирован. Аппаратный STOP сохраняется; авторский счёт
14/20, подтверждённый 9/20. Это сохранение по первичным артефактам, без
повторного анализа и независимого firmware-аудита.

Предыдущее evidence: [threshold caller](mem01-threshold-caller-20261219.md)
и [field-based reuse slice](mem01-reuse-field-slice-20261219.md).

## Источник и условия выбранного пути

По `manifest.txt:1–3`, marked RTOS
`F:\TEMP\opencode\yi-preserved-20261219\yi-localbusy-v2-2749r-marked.a9s`,
SHA-256 `38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`,
автором проверен до и после. ARM LE32 v7; runtime
`a0100000..a0824f67`, file offset = VA − `a0100000`; metadata imageBase
`00000000` отдельно. При сохранении source hash повторно не пересчитывался.

По `findings.txt:1–3` и `slice.txt:3–86`, выбран switch index 8,
target `a0468c84`. Результат helper на `sp+6c` сравнивается с 3
инструкцией `a0468ce8`, при неравенстве `a0468cf4` отводит путь.
Дальнейшие условия включают успешный `a046c20c` и ненулевое
`[r4+0x74]` на выбранной ветви. `a0468374..78` задаёт
`[sp+0x14]=sp+0xcc`, `a04683ac` задаёт `r11=sp+0x98`.
`a0468c88` задаёт `r4=0`; `a0468cf8..a0468d18` обнуляет три слова
на `sp+0xcc`, `sp+0xd0`, `sp+0xd4`. Затем `a0468d44` загружает
`r4=[r5+0xfc]`. Фактическая достижимость и значения runtime неизвестны.

## Слова descriptor

По `findings.txt:3–9` и `slice.txt:45–86,95–137`, формулы относятся
к указанным чтениям/записям выбранного пути при обычном отсутствии
aliasing через внешние вызовы; они не устанавливают стабильность данных
при неизвестных изменениях.

| Смещение | Авторское выражение и основание |
|---|---|
| `+0` | `5 \| ((*(u32 *)(r4+0x84) & 0xffff) << 16)`. `a0468ee4..a0468ee8` сохраняют low halfword во временный slot, `a0468f1c` и `a0468f30` переносят его в `+2`; `a0468f28` пишет byte 5 в `+0`. Byte `+1` остаётся нулём при указанном условии. |
| `+4` | `*(u32 *)(r4+0x88) & 0xffff`. `a0468eec..a0468ef0` сохраняют low halfword, `a0468f20` и `a0468f34` переносят его в `+4`; верхняя половина остаётся нулём при указанном условии. |
| `+8` | Инкрементированное modulo 2³² слово `context+0xb424`: `a0468d9c..a0468db4` получает context из `[[sp+0x10]+0x144]`, обновляет поле и кладёт то же значение на `sp+0xd4`. Семантика поля неизвестна. |

До чтения полей `a0468e70` вызывает `a0468154([r5+0x10],r4+0x4c)`;
его эффекты вне scope. `findings.txt:9` также отмечает более ранний
необязательный indirect callback `a0468dd8` с аргументами `[sp+0x1c]`
и byte `[r7+0xe9]`; его эффекты и возможные aliases непрозрачны.
Этот callback отсутствует в выбранных диапазонах `slice.txt`, поэтому
здесь он указан как авторское наблюдение, не как отдельно воспроизведённый
по данному slice факт.

## Wait, enqueue и consumer

`slice.txt:122–137`: `a0466c38` на `a0468f04` при результате −1 ведёт
через `a03bc320(100)` к повтору; иначе подготавливаются поля и
`a0468f38` вызывает `a0468240`. Literal `a04693ac` имеет значение
`a19c95d0`, file offset `003693ac` (`slice.txt:188`).
`slice.txt:139–181` показывает копирование трёх слов в ring, увеличение
write pointer на 12 и условный wrap. Это 12-byte entry, не свидетельство
копирования payload и не классификация значений слов.

`slice.txt:182–187`: references-to `a19c95d0`, `a19c9be4`, `a04693ac`
в скопированном `-noanalysis` проекте пусты. Неполные xrefs не доказывают
отсутствие consumer.

## Артефакты и воспроизводимость

Каталог `F:\TEMP\opencode\yi-preserved-20261219\mem01-descriptor-provenance-20261219`.
`manifest.txt` содержит полную final command:

```text
E:\Soft\ghidra_12.2_PUBLIC\support\analyzeHeadless.bat Z:\opencode\mem01-descriptor-provenance-20261219 DcfIsolated -process yi-localbusy-v2-2749r-marked.a9s -noanalysis -scriptPath F:\TEMP\opencode\yi-preserved-20261219\mem01-descriptor-provenance-20261219 -postScript DescriptorSlice.java F:\TEMP\opencode\yi-preserved-20261219\mem01-descriptor-provenance-20261219\slice.txt -readOnly -log F:\TEMP\opencode\yi-preserved-20261219\mem01-descriptor-provenance-20261219\headless-final.log
```

Проект `DcfIsolated` скопирован из исторического изолированного проекта;
его временный путь на `Z:` — ограничение долговременной воспроизводимости.
Manifest сообщает exit 0; `invocation-final.log:38–43` подтверждает
read-only обработку, script и discard, но сам по себе exit code не печатает.
В двух final logs совпадений `SCRIPT ERROR` или `REPORT ERROR` не найдено.
Начальные `headless.log` и `invocation.log` относятся к предыдущей версии
скрипта, не к final run.

| Файл | SHA-256 |
|---|---|
| `DescriptorSlice.java` | `00f28c5c9bd920339cc93bef0a88ac8cda88d82444b91c3fb9b51e929c945d26` |
| `slice.txt` | `cdaa07b8a976903a77db78e5b172f4547d08ab2a378170d2fd240fc8b1244c7b` |
| `headless-final.log` | `6e09fc20d2dee4d0a27c878eaf40b2970116e91ac7538360bdbeac2fe7b6ad08` |
| `invocation-final.log` | `7b36bf8edebda84945b30bbf72b941ac58301e18d62f607791b957324a153c10` |

Все четыре hashes пересчитаны при сохранении и совпали с manifest.
Дополнительно пересчитаны, но не заявлены в manifest:
`findings.txt` — `23d32773bd0b15889dee0697a767ca8119c3433677ea460ff23aab29dc6cc7a9`;
`manifest.txt` — `ab21154c4a4cc9a5963450e1f584f08bfd7900781e12d99a02356dcd7b4e1849`.
Наличие hashes не является проверкой семантики firmware.

## Следующий отдельный пакет

Пакет `mem01-descriptor-consumer-20261219` уже выполняется отдельно:
raw literals / MOVW-MOVT scan вместо пустых xref и максимум три новых CFG.
Его результат здесь не заявляется.
