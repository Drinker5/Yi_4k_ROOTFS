# DSP-02: допуск shipped object

## Решение

**Пакет не допущен: нет различающего источника.**
Проверен один конкретный кандидат, ранее оставленный непроверенным в
[журнале источников](dsp02-source-search-ledger-20261219.md#конечная-сверка-amboot):
`src/bld/dsp/s2l/dsp_bo.o_shipped`. Выполнено только чтение ELF metadata,
без дизассемблирования, Ghidra, исполнения, эмуляции или обращения к устройству.

Недостающее условие DSP-02 — применимая семантика выбранной кодировки
`0x700203e7` либо различающее опровержение гипотезы с доказанными
предпосылками. Метаданные этого объекта не дают конкретной связи с таким
условием. Это не доказательство отсутствия релевантных сведений внутри
машинного кода или во всём SDK; машинный код не исследовался.

## Точный источник

- Репозиторий: `hello/kasa`, commit
  `762398dc7ceff508a4ac834ff93b14955d802328`.
- amboot tree: `507b81c9a2df5863cb07ca520e65d4e6aa9fc990`.
- Путь относительно этого tree: `src/bld/dsp/s2l/dsp_bo.o_shipped`.
- Git blob: `19d2bc153415d29bef9016b3d310f5387361576b`.
- Размер: **2832 байта**.
- SHA-256: `69ccc32ad066e86fac9a12749a37f31bb37d2f5daad06fa41d5b2140785fd807`.
- [Tree API](https://api.github.com/repos/hello/kasa/git/trees/507b81c9a2df5863cb07ca520e65d4e6aa9fc990?recursive=1)
  вернул HTTP 200, `truncated=false` и указанный blob.
- [Blob API](https://api.github.com/repos/hello/kasa/git/blobs/19d2bc153415d29bef9016b3d310f5387361576b)
  вернул HTTP 200. Base64 декодирован в памяти.

Это сторонний S2L-материал, не доказанная семантика целевого A9SE DSP.
Объект relocatable: runtime mapping и точка входа для целевого DSP
не установлены и не назначались.

## Наблюдаемые метаданные

Следующее — транскрипция результатов инструментов, не сохранённый raw HTTP:

```text
ELF magic: 7f 45 4c 46
EI_CLASS=1 (ELF32), EI_DATA=1 (little-endian)
e_type=1 (ET_REL), e_machine=40 (EM_ARM)
.text: 1080 bytes
.rel.text: 248 bytes
.data: 4 bytes; .bss: 20 bytes
.symtab: 432 bytes; .strtab: 264 bytes
.debug* sections: none
Nonempty symbol names: 19
Matches cust[1-8]|orccode|orcme|orcmdxf|opcode|intrinsic: 0
```

Читались ELF header, section names и symbol names, не инструкции и не
семантика функций. Отсутствие DWARF и совпадений имён не исключает
встроенные данные или косвенные обращения. Назначение объекта сверх этих
метаданных не устанавливается; защитное назначение не предполагается.

## Проверка допуска

| Требование плана продолжения | Результат |
|---|---|
| ID и пробел критерия | DSP-02, конкретные эффекты выбранной vendor-кодировки |
| Реальный идентифицированный источник | Есть: pinned blob, размер, SHA-256 |
| Отличие от прежнего метода | Первичное чтение metadata ранее непроверенного object; не повтор host-text scan |
| Два исхода, различающие семантическую гипотезу | Не заданы: нет применимого определения operands/effects |
| Mapping/точка входа и обоснованный Ghidra-путь | Для целевой DSP-кодировки не установлены |

Наличие нового бинарного файла само по себе не проходит
[допуск пакета](../../analysis-next.md#3-допуск-нового-аналитического-пакета).
Продолжение дизассемблированием произвольных функций не назначено.
Это ограниченный отказ допуска одного кандидата, не исчерпание всех методов.

## Воспроизведение хеша

Команда выполнена в памяти, без сохранения бинарника или запуска исходников:

```python
import urllib.request, json, base64, hashlib
url = "https://api.github.com/repos/hello/kasa/git/blobs/19d2bc153415d29bef9016b3d310f5387361576b"
with urllib.request.urlopen(url, timeout=30) as response:
    obj = json.load(response)
data = base64.b64decode(obj["content"])
print(obj["sha"], len(data), hashlib.sha256(data).hexdigest())
```

Выход: указанные blob, **2832** и SHA-256; shell exit **0**.
ELF metadata отдельно прочитаны через `DataView` с little-endian полями
`e_type`, `e_machine`, `e_shoff`, `e_shentsize`, `e_shnum`, `e_shstrndx`;
для symbol table использованы её `sh_link` и `sh_entsize`.

**DSP-02 OPEN; 14/20 авторски, 9/20 подтверждено.**
Аппаратный STOP и остановленные защитные ветви сохранены.
