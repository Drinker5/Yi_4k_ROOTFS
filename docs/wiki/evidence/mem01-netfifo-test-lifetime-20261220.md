# MEM-01: ограниченный `libambanetfifo_test` callback

**PARTIAL.** Найден ранее не описанный в проверенных ledger callback этого
ELF; он использует те же NetFifo API, но выполняет собственное условное
чтение и копирование перед Remove. Это новый локальный клиентский контракт,
не доказательство DSP retention, общей coherency или выполнения полного
[критерия MEM-01](../../firmware-analysis-plan.md). Счёт без изменения:
14/20 авторски, 9/20 подтверждено. Аппаратный STOP сохранён.

## Идентичность и проверка дубля

Исходник —
`\\wsl.localhost\Ubuntu-22.04\home\gleb\yi-build-stage2\base-tree\usr\bin\libambanetfifo_test`,
8408 байт, ELF32 ARM little-endian EXEC; SHA-256 до и после:
`05a28e9d4acd629558af4bf977c55642e261d19da8f8156a137ab177c648075b`,
совпадает с [inventory](linux-userspace-manifest-20261219.csv) и
[provenance](linux-inventory-provenance-20261219.md). Это не readback камеры.

`example_framer` имеет другой SHA
`860c88b0271b7fb79feba60cdc6319b4f69898c7f5e71eb7c67bc8fce9cdca84`,
другой Build ID и `.text`: у test 2396 байт, SHA
`90321cf83a7903d000cbbfae44ad473e24d276387a43b777fe52dabb0c2dda4f`,
у framer 2656 байт, SHA
`746e72b3b40575ef1c90c44a0761f04230ac2703ecf2787b0d26ba7b29c19bcf`.
628 байт распознанного body callback test отсутствуют как точная
непрерывная последовательность как во framer, так и в ранее исследованном
`liveMediaServer`; это исключает **побайтовый дубль указанного body**, не
доказывает отсутствие семантической изоморфности. Проверенный поиск по
`docs/wiki` нашёл имя test только в inventory. Прежний
[Live ownership](shared-payload-ownership-20261219.md) уже исследовал
общие Peek/Remove API и другой consumer; этот срез их реализацию не повторяет.

## Выбранный статический контракт

Изолированный Ghidra export распознал `cbFrameReady`
`00011324..00011597`, все инструкции и ветви до return `00011594`.
ELF symbol размером 672 байта включает также следующий literal pool;
не считать эти данные пропущенным продолжением инструкций. ImageBase
`00010000`, первый PT_LOAD offset 0, VA `00010000`, filesz `0x19bc`:
для следующих точек file offset = VA − `0x10000`; runtime load bias не
наблюдался.

* `00011324..38`: допускаются только event `0x04000001` или `0x04000002`;
  иначе печать и общий return 0 без Peek/Remove.
* `0001133c..54` сохраняет callback handle `H` в stack `sp+0`, ставит
  `sp+4=0`, вызывает `AmbaNetFifo_PeekEntry(sp,sp+0x10)`.
  Raw call `00011354 18feffeb`, file offset `0x1354`. Второе слово
  request равно 0; не приписывать ему неподтверждённое имя index.
  Ненулевой результат Peek ведёт к печати и return 0 **без Remove**.
* При нулевом результате descriptor находится на `sp+0x10`:
  byte `+0x10` читается `00011390`, pointer `+0x14` — `000113a8`,
  word `+0x18` — `000113ac`. При byte `!=1` callback сразу идёт
  к Remove, без показанного локального payload read. Этот body не
  классифицирует такую ветвь как EOF; отдельного доказанного EOF guard
  здесь нет.
* При byte `==1` читается byte по `pointer+4`; при выбранных условиях
  циклы `00011490..9c` и `00011538..58` копируют отдельные диапазоны
  из payload в глобальные buffers и дополняют нулями **до Remove**.
  Эти копии ограничены выбранными ветвями, не являются копированием
  всего кадра. На иных ветвях `00011468` до Remove вызывает единственный
  исследованный helper `0001121c`: тот циклически читает байты указателя
  и печатает их; значения длины в callback — `0x40`, `0x80` или
  `0x100` по соответствующим ветвям. Достижимость, валидность указателя,
  допустимость диапазона и исход внешних вызовов — предпосылки.
* `00011430..40` формирует по `sp+8` пару `{H,1}` и вызывает
  `AmbaNetFifo_RemoveEnrty(sp+8)`; raw call `00011440 0efeffeb`,
  offset `0x1440`. Это тот же сохранённый входной handle H, а не указатель
  на скопированный payload. Return Remove не проверяется; далее
  `00011444 → 0001158c..94` возвращает 0 без дальнейших локальных
  обращений к payload. Последствия и возможные обращения внутри самих
  NetFifo/других внешних вызовов этим пакетом не раскрыты.

Ветви копирования не доказывают, что producer удерживает исходный буфер
до Remove или что копии обслуживают всех readers. Условные call paths
не являются runtime-наблюдением; helper, API и их data semantics вне
описанного остаются ограничениями.

## Первичные файлы и проверки

`F:\TEMP\opencode\yi-preserved-20261219\mem01-netfifo-test-lifetime-20261220\`
содержит `manifest.txt`, команды, `functions-xrefs.txt`,
`frame-callback.txt`, `diagnostic-helper.txt`, ELF metadata, сравнение
байтов, скрипты и логи. Xrefs `00011354` и `00011440` указывают оба
вызова на один callback; `main` имеет ссылку на его адрес `00010d68`,
что само по себе не доказывает runtime регистрацию.

Оба read-only `-process -noanalysis` и отдельный import завершились exit 0;
process logs показывают read-only, но явной строки `discard` нет.
`SCRIPT ERROR`/`REPORT ERROR` в проверенных логах не найдено.
`frame-callback.txt` SHA-256
`683daf015520ba7502b2d529cfb167a7f948bcc0f1b852607409d2252080bd75`;
`diagnostic-helper.txt`
`e289649f2cd6e312d6224bb7f1c3cda05ef5cd3acd1cde8d7e29362bf5c81185`.
Полный перечень hashes и вызовы — в manifest; GUI/shared база и исходные
ELF не изменялись.

В начале branch `feature/usb-webcam`, HEAD
`db3f45dd88caca5282c093b479643aa69e437990`; ранее существовавшие чужие
изменения не затрагивались. Target, камера, SD, USB, сеть устройства и
эмуляция не использовались; commit/push не выполнялись.
