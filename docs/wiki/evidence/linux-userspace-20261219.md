# Linux userspace: локальное измерение, 2026-12-19

Источник: `/home/gleb/yi-build-stage2/base-tree`, локальная копия,
не readback камеры. Смежный RFS-раздел идентифицирован в
[system map evidence](system-map-offline-20261219.md); связь каждого файла
дерева с RFS не перепроверена. `readelf` хоста: GNU Binutils for Ubuntu
2.38. ARM-код не исполнялся. Полный manifest теперь сохранён в
[CSV](linux-userspace-manifest-20261219.csv): 245 строк и 245 уникальных путей.
Ниже сохранены исходные агрегаты, выборка и команды воспроизведения.

## Результат измерения

```text
ELF 245 readelf_errors 0 types {('ELF32', 'ARM', 'EXEC'): 87, ('ELF32', 'ARM', 'DYN'): 121, ('ELF32', 'ARM', 'REL'): 36, ('ELF64', 'Advanced Micro Devices X86-64', 'EXEC'): 1} interpreters {'/lib/ld-linux-armhf.so.3': 98, '/lib64/ld-linux-x86-64.so.2': 1}
symlinks_all 832 unique_hashes 242
ELF 245 ko 36 other 209 symlinks_all 832 symlink_dirs 16
```

Число symlink — все типы, не ELF aliases; отдельное разрешение ссылок
приведено ниже. Число уникальных хешей — не число файлов или инод.
Число interpreter — количество ELF с указанным PT_INTERP, не загрузки.

## Измеренные строки выборки

Колонки: `path size sha256 class machine type interpreter needed`; `-`
означает отсутствие соответствующего вывода, не успешное разрешение.

```text
bin/busybox 892368 8e1e2f7ca7653830e804312fcb482ee2e98eaee3c2e9bf57dc0403054dfdece2 ELF32 ARM EXEC /lib/ld-linux-armhf.so.3 libtirpc.so.1,libm.so.6,libc.so.6
usr/bin/ipcbind 7836 d8aded0854b07ffcd431c20d7811bd5c384c5de0e927b6be5daa4eb47a737162 ELF32 ARM EXEC /lib/ld-linux-armhf.so.3 libnsl.so.1,libcrc.so,libcrc_priv.so,libaipc_cfg.so,libc.so.6
usr/bin/util_svc 5912 a32198c68fe4f8bcd334da7fe558b3f8e81543db4ea36846ffaa1efaa7d74e06 ELF32 ARM EXEC /lib/ld-linux-armhf.so.3 libnsl.so.1,libpthread.so.0,libambaipc.so,libaipc_cfg.so,libc.so.6
usr/bin/AmbaNetFifoDaemon 12372 68c71767326a783c0071beae8f1ad47e1f77efa848c5944bd33b15514cc69f40 ELF32 ARM EXEC /lib/ld-linux-armhf.so.3 libpthread.so.0,libnsl.so.1,libtirpc.so.1,libambaipc.so,libambamem.so,libambasocksvc.so,libgcc_s.so.1,libc.so.6
usr/bin/AmbaEventNotifyDaemon 6400 2421353d763136889373b0def2539cd090cd8444bf9e5e293a2b708e6feee524 ELF32 ARM EXEC /lib/ld-linux-armhf.so.3 libambaipc.so,libambasocksvc.so,libc.so.6
usr/bin/SendToRTOS 6108 dc1251141cd9a3c919ae564a78c0b50151759532b73b4a5ed4394093463cff44 ELF32 ARM EXEC /lib/ld-linux-armhf.so.3 librt.so.1,libutil.so.1,libambaeventnotifier.so,libc.so.6
usr/bin/liveMediaServer 399776 12ea459be057d8de91b5620495a63fee7bd12818cef4a43a6a8a48e0decbe916 ELF32 ARM EXEC /lib/ld-linux-armhf.so.3 libambanetfifo.so,libpthread.so.0,libstdc++.so.6,libm.so.6,libgcc_s.so.1,libc.so.6
usr/bin/rpcbind 34920 85cdb83777e0e8d2a295b78212e229664ccb3441f6b29ca137df5980717e5642 ELF32 ARM EXEC /lib/ld-linux-armhf.so.3 libtirpc.so.1,libpthread.so.0,libc.so.6
usr/bin/remoteapi_disc_daemon 6256 a44b4a7cd022e91e0a7b03a9b64cea55e9c4b06c043729ab62f267bfbbbcadb4 ELF32 ARM EXEC /lib/ld-linux-armhf.so.3 libpthread.so.0,librt.so.1,libutil.so.1,libnsl.so.1,libcrc.so,libambamem.so,libambaipc.so,libcrypto.so.1.0.0,libpkgencap.so,libc.so.6
usr/sbin/cherokee-worker 525912 ecc82940e878bc05c06b76fe4dd9d5f67ed44a83ef7b03b0fe40f52ed13873c8 ELF32 ARM EXEC /lib/ld-linux-armhf.so.3 libcrypt.so.1,libssl.so.1.0.0,libpthread.so.0,libcrypto.so.1.0.0,libdl.so.2,libc.so.6
```

## Воспроизводимый read-only генератор CSV

Команда ниже генерирует полный manifest на хосте; её вывод сохранён
отдельным CSV по ссылке выше. `os.walk` без `followlinks` не следует ссылкам;
`st_dev` ограничивает обход исходной filesystem. Обычный файл определяется
через `lstat`/`S_ISREG`, в том числе `.ko`. Пустые `interpreter` и `needed`
— отсутствие строки в выводе `readelf`, не проверка runtime.

```bash
python3 - <<'PY'
import csv, hashlib, os, re, stat, subprocess, sys
p = '/home/gleb/yi-build-stage2/base-tree'
dev = os.stat(p).st_dev
w = csv.writer(sys.stdout, lineterminator='\n')
w.writerow(['path','size','sha256','class','machine','type','interpreter','needed'])
rows = 0
for d, dirs, names in os.walk(p, followlinks=False):
    dirs[:] = sorted(n for n in dirs
                     if not os.path.islink(os.path.join(d,n))
                     and os.stat(os.path.join(d,n)).st_dev == dev)
    for name in sorted(names):
        x = os.path.join(d, name)
        st = os.lstat(x)
        if not stat.S_ISREG(st.st_mode) or st.st_dev != dev:
            continue
        with open(x, 'rb') as f:
            data = f.read()
        if not data.startswith(b'\x7fELF'):
            continue
        r = subprocess.run(['readelf', '-h', '-l', '-d', x],
                           capture_output=True, text=True, check=True)
        def field(k):
            m = re.search(r'^\s*'+k+r':\s*(.*?)\s*$', r.stdout, re.M)
            return m.group(1) if m else ''
        i = re.search(r'Requesting program interpreter:\s*([^\]]+)', r.stdout)
        needed = re.findall(r'\(NEEDED\).*?\[(.*?)\]', r.stdout)
        typ = field('Type').split()
        w.writerow([os.path.relpath(x,p), st.st_size, hashlib.sha256(data).hexdigest(),
                    field('Class'), field('Machine'), typ[0] if typ else '',
                    i.group(1) if i else '', ';'.join(needed)])
        rows += 1
print('ELF rows:', rows, file=sys.stderr)
PY
```

Предыдущее измерение aggregate использовало `os.walk(..., followlinks=False)`,
но **не проверяло `st_dev`**. Сверка множеств и ссылки проверены ниже.
Полный CSV сохранён и проверен в последующем проходе, описанном ниже.

## Повтор 2026-12-19: множества и symlink aliases

Выполнена команда ниже. Абсолютный target ссылки трактуется относительно
`base-tree`, а не корня хоста; `..` выше root и другой `st_dev` относятся
к `outside-unknown`. `broken` включает ошибки `lstat` и промежуточный
не-каталог, то есть это не классификация каждой причины ошибки. Для
циклов используется повтор состояния и ограничение 100 переходов; эти
случаи объединены в `cyclic-or-depth`. Ссылки не переходят на внешнюю FS.
Результат классифицирует все 832 ссылки, в том числе ссылки на каталоги.

```bash
python3 - <<'PY'
import os,stat,subprocess,collections
p='/home/gleb/yi-build-stage2/base-tree'; dev=os.stat(p).st_dev
find=subprocess.run(['find',p,'-xdev','-type','f','-print0'],capture_output=True,check=True).stdout.split(b'\0'); canonical=set()
for raw in find:
 if raw:
  x=os.fsdecode(raw)
  with open(x,'rb') as f:
   if f.read(4)==b'\x7fELF': canonical.add(os.path.relpath(x,p))
generated=set(); links=[]
for d,ds,ns in os.walk(p,followlinks=False):
 for n in list(ds):
  x=os.path.join(d,n)
  if os.path.islink(x): links.append(x); ds.remove(n)
  elif os.stat(x).st_dev!=dev: ds.remove(n)
 for n in ns:
  x=os.path.join(d,n); s=os.lstat(x)
  if stat.S_ISLNK(s.st_mode): links.append(x)
  elif stat.S_ISREG(s.st_mode) and s.st_dev==dev:
   with open(x,'rb') as f:
    if f.read(4)==b'\x7fELF': generated.add(os.path.relpath(x,p))
def resolve(link):
 pending=os.path.relpath(link,p).split('/'); stack=[]; seen=set(); hops=0
 while pending:
  c=pending.pop(0)
  if c in ('','.'): continue
  if c=='..':
   if not stack: return 'outside-unknown'
   stack.pop(); continue
  x=os.path.join(p,*stack,c)
  try: s=os.lstat(x)
  except OSError: return 'broken'
  if s.st_dev!=dev: return 'outside-unknown'
  if stat.S_ISLNK(s.st_mode):
   hops+=1
   state=(tuple(stack),c,tuple(pending))
   if state in seen or hops>100: return 'cyclic-or-depth'
   seen.add(state); t=os.readlink(x)
   if t.startswith('/'): stack=[]
   pending=t.split('/')+pending
  else:
   stack.append(c)
   if pending and not stat.S_ISDIR(s.st_mode): return 'broken'
 path='/'.join(stack)
 if path in generated: return 'elf-alias'
 return 'non-elf'
counts=collections.Counter(resolve(x) for x in links)
print('canonical_elf',len(canonical),'generator_elf',len(generated),'missing_in_generator',len(canonical-generated),'extra_in_generator',len(generated-canonical))
print('symlinks',len(links),' '.join(f'{k}={counts[k]}' for k in ['elf-alias','non-elf','broken','cyclic-or-depth','outside-unknown']))
PY
```

Фактический вывод:

```text
canonical_elf 245 generator_elf 245 missing_in_generator 0 extra_in_generator 0
symlinks 832 elf-alias=460 non-elf=368 broken=4 cyclic-or-depth=0 outside-unknown=0
```

В этом проходе сверялись правила формирования множества; проверка
сохранённого CSV выполнена позднее и описана ниже. `non-elf` включает каталоги и другие
существующие объекты; четыре `broken` не обязательно отсутствующие файлы.

## Сохранение и проверка полного CSV

Источник генерации и сверки: отчёт `yi-build`,
сессия `ses_d72015424ffejYHqcfSMUcD55j`. До записи проверено отсутствие
целевого файла; `noclobber` запрещал перезапись. Сохранена генерация данных,
а не результат исполнения ARM-программ:

```powershell
wsl -d Ubuntu-22.04 -- bash -c 'set -o noclobber; set -o pipefail; sed -n "49,82p" /mnt/e/Coding/Yi_4k_ROOTFS/docs/wiki/evidence/linux-userspace-20261219.md | bash > /mnt/e/Coding/Yi_4k_ROOTFS/docs/wiki/evidence/linux-userspace-manifest-20261219.csv'
```

Это точная историческая команда: номера строк относились к версии документа
до добавления ссылки на CSV. Для повторной генерации следует использовать
целиком блок Python из раздела генератора, а не текущие номера строк.

По отчёту Build сохранённый CSV повторно сопоставлен с canonical
`find -xdev` + ELF magic и `readelf`: 245 файлов, missing 0, extra 0,
расхождений размеров, SHA-256 и ELF-полей 0.

Координатор отдельно прочитал фактический CSV через PowerShell:

```powershell
$p='docs/wiki/evidence/linux-userspace-manifest-20261219.csv'
$rows=Import-Csv $p
$rows.Count
($rows.path | Sort-Object -Unique).Count
(Get-Item $p).Length
(Get-FileHash $p -Algorithm SHA256).Hash.ToLowerInvariant()
```

```text
Rows        : 245
UniquePaths : 245
Bytes       : 41173
SHA256      : 1c0c420e9c940b159d00c8b7cc78cf342aeaab136393629ae9cca99ffe58f73d
```

Последняя проверка независимо подтверждает сохранённый артефакт и его
число строк, но не повторяет сверку всех исходных ELF-полей, выполненную
Build. Наличие ELF, interpreter и NEEDED не доказывает runtime-загрузку,
разрешение зависимостей или работу на камере.
