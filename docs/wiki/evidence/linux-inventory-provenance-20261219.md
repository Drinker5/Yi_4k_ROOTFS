# LNX-01: provenance inventory, 2026-12-19

**Вердикт автора: критерий LNX-01 выполнен для указанного выбранного
rootfs, ожидается итоговая проверка.** Исторический baseline указал именно
[точный SquashFS provenance и machine-readable aliases](firmware-plan-baseline-20261219.md);
[критерий LNX-01](../../firmware-analysis-plan.md) требует manifests и
повторной сверки состава/полей с точным rootfs. Это авторская оценка,
не итоговая независимая проверка и не изменение плана.

## Цепочка существующих свидетельств

* [INV-01 manifest и описание](firmware-payload-manifest-20261219.md#повторное-извлечение-stock-rfs-и-aliases),
  [CSV](firmware-payload-manifest-20261219.csv) и
  [переданный аудит](firmware-inv01-audit-20261219.md#rfs-и-provenance):
  stock `stock-v1.10.52.bin`, SHA-256
  `d24ce6c53fa2811fe42a11290c23cffbf8f3a1e9b66789a3a04d30db19549c5b`,
  структурный slot 8, интервал `[0x1d403e8,0x38723e8)`, 28516352 байта,
  совпал с `base-parts/_part_rfs.a9s`, SHA-256
  `43f69b3148b143bec882c3de4f2601be9f75a7b652f2e4ef07da4289a3efc1f7`.
  SquashFS 4.0, LZO; это локальный stock, не readback камеры.
* Сохранённый первичный журнал
  `F:\TEMP\opencode\yi-preserved-20261219\inv01-rootfs-proof-20261219-r4.log`,
  строки 1–4, 16–23: успешное извлечение в
  `/home/gleb/yi-inv01-rfs-_0rekn84/tree`; 245 ELF в fresh и base,
  missing/extra/size-hash differences 0 относительно
  [ELF CSV](linux-userspace-manifest-20261219.csv). Для 36 обычных `.ko`
  различий множеств нет; это **подмножество 245 ELF**, не дополнительные
  36. 832 symlinks в каждом дереве, различий текста target или разрешения 0.
  Сравнение и resolver — [скрипт INV-01](firmware-payload-evidence-20261219.py),
  функции `inventory` и `resolve`, строки 50–145.
* Поля ELF и модулей ранее сверены по base-tree: см.
  [userspace](linux-userspace-20261219.md#сохранение-и-проверка-полного-csv)
  и [modules](linux-modules-20261219.md#независимая-проверка).
  На fresh дереве INV-01 повторно сравнивал состав, размеры и хеши ELF,
  множества модулей и ссылки, но не запускал заново `readelf` или `modinfo`.
  Перенос полей основан на равенстве идентичности файлов, а не на новой
  проверке этих инструментов на fresh.

## Текущее read-only наблюдение aliases

Журнал содержит агрегаты, а не построчные записи. Поиск `*alias*.csv` в
проекте и `*alias*` в сохранённой папке F: не обнаружил готового списка.
Поэтому разрешённый обход **уже сохранённого fresh-дерева**, без нового
извлечения, хеширования и test cycle, использовал оригинальную `resolve`
из INV-01 и множество путей из ELF CSV. Результат: 832 ссылки;
`elf-alias=460`, `non-elf=368`, `broken=4`, `cycle-or-depth=0`,
`outside=0`. Совпадение агрегатов с журналом не является повторной сверкой
двух деревьев. Resolver возвращает ровно один класс для каждой ссылки,
поэтому три непересекающиеся категории дают 832 = 460 + 368 + 4.

[Машиночитаемый CSV](linux-elf-aliases-20261219.csv) сохранён из этого
обхода: заголовок `path,link_target,class,resolved_path` и 464 строки
данных, в том числе 460 `elf-alias` и 4 `broken`. Пути относительно
сохранённого fresh-дерева; для `broken` конечный путь пуст. Остальные 368
`non-elf` в этот manifest ELF aliases не включены. Запись создавалась с
`CreateNew`, без перезаписи существующего файла.

Четыре `broken`: `dev/log → ../tmp/log`, `etc/mtab → ../proc/mounts`,
`etc/ppp → /tmp/ppp`, `etc/resolv.conf → ../tmp/resolv.conf`.
Это не успешные ELF aliases; причина ошибки разрешения и runtime-состояние
не устанавливаются. `non-elf` включает каталоги и прочие существующие
объекты. Абсолютный target трактуется внутри rootfs, переход за root или
другую filesystem запрещён; цикл или глубина от 100 переходов ограничены.
Промежуточный не-каталог и ошибка `lstat` также дают `broken`.

Для воспроизведения построчного read-only вывода на хосте WSL, без записи
и запуска firmware:

```bash
python3 - <<'PY'
import ast, collections, csv, os, stat, sys
from pathlib import Path
e = Path('/mnt/e/Coding/Yi_4k_ROOTFS/docs/wiki/evidence')
node = next(n for n in ast.walk(ast.parse((e/'firmware-payload-evidence-20261219.py').read_text()))
            if isinstance(n, ast.FunctionDef) and n.name == 'resolve')
exec(compile(ast.Module(body=[node], type_ignores=[]), '<original-resolve>', 'exec'))
tree = Path('/home/gleb/yi-inv01-rfs-_0rekn84/tree')
dev = tree.stat().st_dev
with (e/'linux-userspace-manifest-20261219.csv').open(encoding='utf-8-sig', newline='') as f:
    elf = {r['path'] for r in csv.DictReader(f)}
links = []
for d, dirs, names in os.walk(tree, followlinks=False):
    for name in sorted(dirs + names):
        p = Path(d)/name
        s = p.lstat()
        if s.st_dev != dev:
            raise RuntimeError('filesystem boundary: ' + str(p))
        if stat.S_ISLNK(s.st_mode):
            rel = p.relative_to(tree).as_posix()
            cls, target = resolve(tree, rel, elf)
            links.append((rel, os.readlink(p), cls, target))
            if name in dirs:
                dirs.remove(name)
print('TOTAL', len(links), 'CLASSES', dict(collections.Counter(r[2] for r in links)), file=sys.stderr)
w = csv.writer(sys.stdout, lineterminator='\n')
w.writerow(['path', 'link_target', 'class', 'resolved_path'])
w.writerows(sorted(r for r in links if r[2] in ('elf-alias', 'broken')))
PY
```

Сохранённый построчный manifest дополняет прежние агрегаты. Не утверждается
идентичность всего rootfs: не
сравнивались остальные обычные файлы, права, владельцы, время, hardlinks,
содержимое двух исключённых устройств и runtime; дерево могло измениться
после исторического журнала. План и процент здесь не изменяются.
