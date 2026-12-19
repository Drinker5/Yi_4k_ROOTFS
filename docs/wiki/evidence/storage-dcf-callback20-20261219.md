# DCF backend table +0x20: conditional target and key navigation

Source F:\TEMP\opencode\yi-preserved-20261219\yi-localbusy-v2-2749r-marked.a9s SHA256 38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9 size 7491432; raw mapped a0100000..a0824f67, VA-file offset a0100000. Ghidra binary loader reports imageBase 0 but memory block MIN a0100000; no ambiguity about mapping. -readOnly -noanalysis on isolated DcfIsolated, transient functions only, no execution.

## Provenance of one conditional backend

In a044634c, after zeroing 16-byte config, config+0 gets a078a4d0. Call a044c5f8 at a0446370; only if nonzero, a044637c/a0446384 form a078a4ec and a044638c stores it at config+4. If zero the earlier clearing leaves config+4 zero: no assumption that this backend always selected.

Create path a04463c4 reads config words; with valid nonzero config fields and available context, a0446530 sets r3=context+4 and a0446534 calls a044841c(config+8, config+0xc, config+4, context+4). After its lock guard, a0448464 loads the first function pointer of the table passed in third argument, a0448470 calls it with r2=context+4 as output address. For table a078a4ec, raw first word at a078a4ec is 54b944a0 = a044b954. It is an even pointer (A32), not Thumb. In a044b954, success requires available backend entry; at a044ba28/a044ba30 it constructs a078a4ec, a044ba38 writes that value to [backend+0], and a044ba44 stores backend into *output i.e. context+4. Create must return successfully; runtime is not observed. Caller may instead provide a different config/table, so only this branch resolves.

In a04495b4, context+4 supplies backend, [backend] supplies table. After earlier +0x30 callback returns zero and relevant guards pass, a044966c raw 203096e5 loads [table+0x20], a0449674 raw 33ff2fe1 calls it. With the just-proven backend table, slot address a078a50c contains 18b844a0 -> a044b818. Pointer bit0=0, Ghidra TMode=0, and a044b818 raw 38402de9 matches A32. No claim for alternate registrations or mutations.

## a044b818 contract

Inputs r0=backend, r1=nonzero uint key. First calls a044b788 (BEFORE a044b818 checks backend!=0), which reads backend+4/head, +8/tail, +0xc/cached cursor; null backend is not proven safely handled. For valid backend and key, b788 chooses a starting node: null if head null or key<head.value; tail if tail.value<=key; otherwise cursor if nonnull and cursor.value<=key, else head. If head exists and key>=head.value but tail is null it goes to assertion path. On a null helper return b818 starts at backend+4.

For each candidate, compare unsigned key against word node+0. At a044b854 cmp r4,r3; a044b858 bcs follows next at node+0x48 whenever key>=node.value (including equality). First encountered strictly greater word is returned, and a044b85c writes its node address to backend+0xc. Exhausting the chain or an empty head returns 0; cache cursor is not updated in these no-match branches. It is first encountered, not a proven global minimum without sorted-list invariant. Caller a04495b4 uses signed comparisons on callback result, so values with high bit set are handled as negative by caller. User-visible DCF class, global sortedness, data lifetime and runtime success are not proven.

Null key reaches a non-returning assertion; because helper runs first, invalid backend or corrupt pointers may fault before assertions. No universal error claim.

## Reproduction and verification

DcfTables.java and DcfTarget.java use analyzeHeadless Z:\opencode\storage-dcf-search-20261219 DcfIsolated -process yi-localbusy-v2-2749r-marked.a9s -readOnly -noanalysis, postscript with output tables.txt or target.txt. Decompilation and xrefs are in those files; a noanalysis project xref set is not whole-program coverage. validate.py <output> checked source SHA, mapping and 938 instruction instances (550+388) with zero mismatches; raw-validation.txt records initializer, constructor, slot, dispatch, helper and target bytes. All logged TABLES_EXIT, TARGET_EXIT, VALIDATE_EXIT are 0. No hardware/network/shared GUI/Git or wiki changes.

## Проверка переноса

Исходный документ и артефакты находятся в
`F:\TEMP\opencode\yi-preserved-20261219\storage-dcf-callback20-20261219-180826\`.
Пересчитаны **15/15** файлов manifest без расхождений; SHA-256
`SHA256SUMS.txt`:
`afc0bd817d3f88b84325359afd2326bddd709ee17da06cc6b3a2a17ed1c90a10`.
Проверка хешей подтверждает локальную идентичность, не runtime-поведение.

## Переданная независимая raw-сверка

По переданному результату `yi-verifier`: **PASS** для 15/15 хешей manifest
с указанным выше SHA-256, а также source hash и размера. Проверены 550
instruction instances `tables.txt` и 388 `target.txt`: всего 938,
mismatch 0, TMode 0. Сверены slots `0xa078a4ec: 54b944a0 → 0xa044b954`
и `0xa078a50c: 18b844a0 → 0xa044b818`, у обоих указателей bit 0 равен 0;
callsite `0xa044966c: 203096e5`, `0xa0449674: 33ff2fe1`.
Bit 0 инструкционного слова `0xe12fff33` не является битом Thumb-указателя.
Граница независимой проверки — байты, не семантика или runtime.
