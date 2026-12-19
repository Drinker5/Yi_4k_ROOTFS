# DCF backend slot +0x28: bounded conditional contract

Source F:\TEMP\opencode\yi-preserved-20261219\yi-localbusy-v2-2749r-marked.a9s SHA256 38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9 size 7491432; mapped raw VA a0100000..a0824f67, offset=VA-a0100000. The isolated Ghidra project reports imageBase 0 while its memory block starts a0100000: imageBase is not mapped base. Ghidra ARM:LE:32:v7, inspected instructions TMode 0. No target execution, hardware or network.

## Callsite and slot

Given the previously established conditional backend table a078a4ec, slot+0x28 is a078a514, file offset 0x68a514, raw bcb544a0 = a044b5bc, bit0=0: A32. Independently validate source and slot rather than infer target from name. In next-ID a04495b4: after +0x20 returns >0 under signed comparison at a0449684/88 and wait helper a044968c returns zero, a0449694 r1=r4 (key), a0449698 r0=r5 (backend), a044969c branches to error if nonzero; a04496a0 bytes 283096e5 ldr r3,[r6,#0x28], a04496a4 bytes 33ff2fe1 blx r3. Assumes table was not replaced and backend is valid. Following callback signed negative goes to error; zero or positive rejoin result logic. This is a static path, not runtime proof.

## Target a044b5bc and one callee a044aaf0

The target takes r0=backend, r1=key; it reads backend+4, +8 and +0x10 before null checks and calls a044aaf0(head,tail,key,cached_node) at a044b5d8. Null backend can fault before its later assertion; zero key enters assertion only after that helper call. The exact semantic names of these fields are inferred from access patterns, not authoritative structure definitions.

For valid pointers, the helper returns null if tail is null; if tail nonnull and head null it goes to assertion. It returns null when unsigned key is outside [head word0,tail word0]. It selects an initial candidate from head/tail by comparing unsigned numerical differences, possibly preferring the cached node if its key is strictly closer. It traverses node+0x48 in the forward search or node+0x44 in reverse, comparing word node+0 to the input key; it returns a node only on equality, otherwise null on boundary/overshoot. This behavior does not prove ordering or list integrity: search correctness for arbitrary lists is not established.

If helper returns null, target returns 0xffffffff (-1) at a044b660. If it finds a node but [node+0x50]==0, target returns 0 at a044b658 and does not update backend+0x10/+0x14 in that branch. If [node+0x50] is nonzero, a044b600 stores found node at backend+0x10, a044b604 stores that child pointer at backend+0x14, and a044b608 returns word [child+0]. The word might itself be zero; no count meaning or nonzero guarantee is proven. Later caller interprets signed return. No DCF cache completeness, sortedness, object lifetime or runtime behavior is asserted.

Comparison with slot+0x20: that callback returns the first encountered word strictly greater than input and updates backend+0x0c, while this callback searches for an equal input node and uses that node's +0x50 child word, updating different cached fields. No shared sortedness assertion is implied.

## Evidence and reproducibility

DcfSlot28.java exports a04495b4, a044b5bc, a044aaf0 in read-only/noanalysis from Z:\opencode\storage-dcf-search-20261219\DcfIsolated; transient functions only. slot28-export.txt has listings, decompilation, local xrefs and raw table bytes; these xrefs do not represent whole-image coverage. validate.py <output> compares all 287 exported instruction instances with the source: mismatch 0, modes all 0, plus slot and decisive bytes. INITIAL_EXIT=0 GHIDRA_EXIT=0 VALIDATE_EXIT=0; raw-validation.txt and SHA256SUMS.txt retained. No shared GUI, wiki, Git or source image modification.

## Проверка переноса

Исходный документ и артефакты находятся в
`F:\TEMP\opencode\yi-preserved-20261219\storage-dcf-callback28-20261219-181529\`.
Пересчитаны **10/10** файлов manifest без расхождений; SHA-256
`SHA256SUMS.txt`:
`48f75dd06b598e70fe4d3ed64ab36a3f1da4a112c1b7895bc46ff51b558a20a9`.
Проверка хешей подтверждает локальную идентичность, не runtime-поведение.

## Переданная независимая raw-сверка

По переданному результату `yi-verifier`: **PASS** для 10/10 хешей
manifest с указанным выше SHA-256, source hash и размера. Проверены 287
instruction instances, mismatch 0, TMode 0. Сверен slot
`0xa078a514: bcb544a0 → 0xa044b5bc`, bit 0 указателя равен 0;
аргументы и callsite: `0xa0449694: 0410a0e1`,
`0xa0449698: 0500a0e1`, `0xa04496a0: 283096e5`,
`0xa04496a4: 33ff2fe1`. Bit 0 машинной инструкции не является битом
Thumb-указателя. Граница сверки — выбранные байты и instances, не
семантика, runtime или полное покрытие.
