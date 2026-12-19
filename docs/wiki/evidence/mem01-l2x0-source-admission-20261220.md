# MEM-01: допуск источника Linux L2x0 — 2026-12-20

**НЕЯСНО / ПАКЕТ НЕ ДОПУЩЕН.** Ниже — транскрипция переданного read-only
результата `yi-evidence`, не новый анализ и не сохранённый raw export.
Два upstream-файла читались в памяти; отдельного долговременного журнала
их загрузки не заявляется. Повторный сетевой запрос здесь не выполнялся.

Критерий [MEM-01 в плане](../../firmware-analysis-plan.md#граница-и-измерение)
находится в таблице задач; его остаток и статус PARTIAL зафиксированы в
[итоговой матрице](firmware-plan-final-audit-20261220.md#матрица).
Речь об одном обязательстве coherency, не о полном контракте ownership.

## Переданная идентификация источника

Кандидат — upstream stable Linux `v3.10.71` из `gregkh/linux`.
Переданный результат `git ls-remote` для тега: commit
`3f47996f89a9940afe2ff29b53ad219bf1ffc28f`. HTTP 200 сообщён для URL
**по тегу**, а не для запроса по commit:

| Текст upstream по тегу | Переданный SHA-256 содержимого |
|---|---|
| [arch/arm/mm/cache-l2x0.c](https://raw.githubusercontent.com/gregkh/linux/v3.10.71/arch/arm/mm/cache-l2x0.c) | `45e11aeb6bcffc9653d66f980fca0cadc5055afc9964df7778526bacbd1c2982` |
| [arch/arm/include/asm/hardware/cache-l2x0.h](https://raw.githubusercontent.com/gregkh/linux/v3.10.71/arch/arm/include/asm/hardware/cache-l2x0.h) | `41c018b405271062fe88106e41509026cc5233baa4010c7c55485343f6b67bf9` |

Это идентичности и фрагменты переданного результата инструмента. Upstream
текст не устанавливает target VA, происхождение vendor-кода или настройки
конкретного устройства.

## Переданные фрагменты и предел применимости

- `cache_sync` содержит `writel_relaxed(0, base + sync_reg_offset)` и
  `cache_wait(base + L2X0_CACHE_SYNC, 1)`; комментарий:
  `cache operations by line are atomic on PL310`.
- При `CONFIG_CACHE_PL310` показанный `cache_wait` пуст, иначе используется
  polling. При `CONFIG_PL310_ERRATA_753970` для L310 выбирается
  `L2X0_DUMMY_REG`; отдельная ветвь revision `<= R3P0` назначает debug callback.
- В header указаны `CACHE_SYNC` `0x730`, `DUMMY` `0x740`, part ID и
  revision mask. Эти условия и значения не атрибутируются target.

По переданному ограниченному сравнению с [outer cache](mem01-outer-cache-20261219.md)
и [cache map](mem01-cachemap-20261219.md), а также поиску имён файлов,
функций, `sync_reg_offset`, версии и `PL310` в `docs/wiki/evidence`,
точный источник и имена не найдены. Это не исчерпывающий поиск всех
долговременных артефактов. Ближайший ранее рассмотренный CMSIS уже содержал
сопоставление write 0 и target write 1; утверждение «нет polling ⇒ нет
completion» ранее отклонено и здесь не предлагается как новый вывод.

## Решение о допуске

Не подтверждены identity, revision, integration и errata contract target
controller, а также применимая семантика записи `1`; версия Linux их не
устанавливает. Источник не различает для target два возможных исхода:

1. Применимый contract подтверждает write 1 / completion — это закрывает
   лишь одно обязательство coherency, не весь MEM-01.
2. Применимый contract исключает его при **доказанных target-условиях** —
   возможен ограниченный контрпример после отдельной проверки.

Даже доказанный completion не устанавливает DSP payload retention/reuse или
полную coherency. Допуск аналитического пакета не пройден; исчерпание всех
источников не заявляется. Это не повтор ARM PDF или SDK-поиска и не разрешение
нового CFG, target/device-доступа, эмуляции или исследования защит и криптографии.
Статус MEM-01 и счёт плана не изменены.

## Vendor cache candidate ambcache.c

Транскрипция переданного read-only отчёта `yi-evidence`, не сохранённый
raw HTTP log и не новое получение источника. Зеркало `hello/kasa`, commit
`762398dc7ceff508a4ac834ff93b14955d802328`; фактический путь:
`ambarella/kernel/linux-3.10/arch/arm/mach-ambarella/misc/ambcache.c`.
Git blob `586293ede13cb8345db1e9c2a75782e8e216a49f`, SHA-256
`ce1b708a664c6c7b0a84984ea8348cbf7e386f35bed8aba46614a910073968b0`.

[Recursive tree](https://api.github.com/repos/hello/kasa/git/trees/5587773f9ec25caeda8b08444f1b30b0722ed741?recursive=1)
сообщён HTTP 200, `truncated=false`: фильтр cache дал только
`include/plat/ambcache.h` и `misc/ambcache.c`; в первом проходе 20.12.2026
header не читался, `ambcache.c` был единственным полученным blob.
[Header затем прочитан](#целевая-проверка-ambcacheh); [Blob API для C-файла](https://api.github.com/repos/hello/kasa/git/blobs/586293ede13cb8345db1e9c2a75782e8e216a49f)
сообщён HTTP 200. Попытка SHA через `crypto.subtle` завершилась `TypeError`;
тот же blob повторно получен в памяти через PowerShell HttpClient и SHA-256
вычислен там. Header файла заявляет Anthony Ginger, Ambarella Inc, 2004–2010
и старый путь `plat-ambarella`; tree подтверждает фактический путь `mach`.
Зеркало не размещено производителем.

Переданное содержимое: ветвь инициализации `CONFIG_OUTER_CACHE` /
`CONFIG_CACHE_PL310`; при `(CHIP_REV==S2E)||(CHIP_REV==S3)` записывается
`0x222` в `TAG/DATA_LATENCY_CTRL`, затем вызывается
`setup_l2_prefetch_ctrl()` и `l2x0_init(ambcache_l2_base, ctrl, L2X0_AUX_CTRL_MASK)`.
В том проходе headers и зависимости `l2x0_init` не раскрывались. Точный target `CHIP_REV`,
controller revision и errata contract не установлены; семантика `CACHE_SYNC`
write 1 / completion в этом файле не определена. Совпадение `0x222` с target
не доказывает применимость.

Новизна проверена до получения только по пути, имени и blob в
`docs/wiki/evidence`, не по всем артефактам. По **содержанию одного
полученного источника** итог: **НЕЯСНО / ПАКЕТ НЕ ДОПУЩЕН**, не из-за
ограничения пути. Retention/reuse и полная coherency не закрыты; исчерпание
источников не заявляется. Счёт не изменён: 16 DONE, 3 PARTIAL, 1 OPEN.

## Целевая проверка ambcache.h

Транскрипция переданного read-only отчёта `yi-evidence`, не сохранённый raw
HTTP export или долговременный log. В `hello/kasa` на commit
`762398dc7ceff508a4ac834ff93b14955d802328` полностью прочитан
`ambarella/kernel/linux-3.10/arch/arm/mach-ambarella/include/plat/ambcache.h`.
Blob `b83a284b10ad8b00e4b09922eda8310ebbc3103c`, 1583 bytes; SHA-256
`88d3b71d395417b7660990a7860ac6312dc7bd226a31cf39cc3b9801a7f18dc4`.
Один [GET blob API](https://api.github.com/repos/hello/kasa/git/blobs/b83a284b10ad8b00e4b09922eda8310ebbc3103c)
дал HTTP 200; base64 декодирован в памяти. Copyright заявляет Ambarella Inc
2004–2010, Anthony Ginger; GitHub mirror не является vendor hosting.
Header содержит старый `plat`-путь, фактический `mach`-путь — из pinned tree.

При `CONFIG_OUTER_CACHE` объявлены extern `ambcache_l2_enable/disable` и
`ambcache_l2_raw_enable/raw_disable`; иначе inline enable возвращает −1,
disable — 0, raw-функции пусты. Это declarations/stubs без controller ID,
revision, integration base, CacheSync и семантики write 1/completion.
**Пакет не допущен по содержанию прочитанного источника**, не из-за
непрочитанного header. Счёт и статус не изменены; исчерпание не заявляется.

## Кандидат DDI0246B — текст не получен

Транскрипция переданных tool results, не сохранённый первичный файл или log.
Google CSE по запросу `"PL310" "Cache Sync" "write"` вернул кандидат
ARM PrimeCell L2 Cache Controller PL310 TRM, DDI0246B:
[programmer's model](https://support.arm.com/documentation/ddi0246/b/programmer-s-model/about-the-programmer-s-model).
Ограниченный dedup по документам до открытия нашёл H/F, но не B.
Один `webfetch` сообщил `Unable to fetch` без HTTP-статуса; затем один
разрешённый GET PowerShell HttpClient не установил TLS: `SocketException`
10054, remote host closed. HTTP status, final redirect URL, content type,
title, body и SHA не получены. Это не HTTP 403 и не вывод о содержимом.
Обходы, повторы, зеркала и другие версии не использовались; старый H не получали.

**НЕЯСНО / ПАКЕТ НЕ ДОПУЩЕН:** controller contract для target write 1 /
completion и применимость к revision/integration не установлены. Полная
coherency и retention/reuse MEM-01 остаются непокрыты; исчерпание источников
не заявляется. Счёт не изменён: 16 DONE, 3 PARTIAL, 1 OPEN.

## NXP EB810 — текст не получен

Транскрипция переданных tool results, не сохранённый raw HTTP export или log.
[URL из выдачи](https://www.nxp.com/doc/EB810); до fetch ограниченный dedup
docs по `EB810`, URL и `i.MX6Dual/6Quad` дал 0, не полный inventory.
`webfetch`: `Unable to fetch` без status; затем один публичный GET HttpClient:
HTTP 403, final URL тот же, `text/html`, title `Access Denied`, 378 bytes.
SHA-256 **HTML отказа, не PDF**: `0b2c54e91ef82f6ea998575fdd090254efae17c93ebe4558845b19d2a3a5532f`.
Текст PDF, его title, version, date и contract не получены и не оценены; повторов и обходов не было.
**НЕЯСНО / ДОПУСК НЕ ПРОЙДЕН** из-за неполученного текста, не доказано отсутствие источника
или разделов; исчерпание не заявляется. MEM-01 и счёт 16/20 без изменений.

## UG585 — локатор без текста

Транскрипция отчёта `yi-research`: ограниченный dedup docs по UG585, Zynq7000 и docpath — 0, не полный inventory.
SearXNG `googlecse`: `UG585 "Cache Sync" PL310` — 5 сторонних копий, не открывались; `site:docs.amd.com UG585` — 3 официальных результата, `unresponsive_engines: []`.
Первый [официальный URL](https://docs.amd.com/r/en-US/ug585-zynq-7000-SoC-TRM); версия 1.15 English и дата 2026-02-06 — метаданные выдачи, текстом не проверены.
Один webfetch вернул только `AMD Technical Information Portal … Loading application…`, HTTP status не сообщён; PDF, текст CacheSync, явная ссылка на PDF и SHA документа не получены.
Контракт недоступен именно в полученном ответе, невозможность получения вообще не утверждается; применимость Zynq → A9SE не установлена.
**Допуск не пройден:** retention/reuse и полная coherency не закрыты, исчерпание источников не заявляется. 16 DONE, 3 PARTIAL, 1 OPEN без изменений.

## Linux commit: PL310 workaround selection

Транскрипция переданного read-only отчёта, не свежий fetch или raw HTTP log.
GitHub Commit Search `753970 repo:torvalds/linux`: HTTP 200, total 7, получены metadata 7/7; после dedup по SHA/subject/URL в docs (0 совпадений) прочитано одно сообщение.
[Commit cfc1e9a543e3589ba200795b6e7fd8ef4314efdf](https://github.com/torvalds/linux/commit/cfc1e9a543e3589ba200795b6e7fd8ef4314efdf), Pengpeng Hou, `2026-08-30T14:22:44Z`: `ARM: socfpga: select the PL310 erratum 753970 workaround`.
Сообщение исправляет выбор Kconfig в `ARCH_INTEL_SOCFPGA`: вместо несуществовавшего символа PL310 выбирается `PL310_ERRATA_753970`.
Kconfig help в ответе нет, связанный Fixes commit не читался; hardware affected revision, значение записи и completion/polling contract сообщение не определяет.
[Отдельный Kconfig help v3.10.71 затем прочитан](mem01-pl310-753970-help-20261220.md): применимость к target не установлена.
Это первичный источник изменения конфигурации Linux, не аппаратная спецификация и не связь с Ambarella A9SE. Кандидат проверен, для выбранного пробела MEM-01 не подходит; исчерпание не заявляется.
MEM-01 и счёт 16/20 без изменений.
