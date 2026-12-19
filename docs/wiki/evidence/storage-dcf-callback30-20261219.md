# DCF backend slot +0x30: bounded conditional contract

Source F:\TEMP\opencode\yi-preserved-20261219\yi-localbusy-v2-2749r-marked.a9s SHA256 38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9 size 7491432; raw mapped a0100000..a0824f67, file offset=VA-a0100000. In Ghidra BinaryLoader imageBase=0 is metadata, memory block starts a0100000. ARM:LE:32:v7, exported instructions TMode=0. No target execution, device or network.

## Callsite and slot

Given previously established conditional backend table a078a4ec, slot+30 at a078a51c file offset 0x68a51c is raw fcb344a0 = a044b3fc. Pointer bit0=0; target instruction a044b3fc bytes f8402de9 is A32, TMode=0. Runtime table selection, object lifetime and no intervening mutation remain conditions.

On next-ID a04495b4, nonzero context, key and third input plus successful lock, valid backend/table and a0447e94 returning zero are required. a0449648 raw 0920a0e1 sets r2=r9 (original third input); a044964c raw 303096e5 loads [vtable+0x30]; a0449650 raw 0500a0e1 sets r0=backend; a0449654 raw 0410a0e1 sets r1=key; a0449658 raw 33ff2fe1 calls. a0449660 signed negative maps to -1; zero passes to slot+0x20 path; positive is passed as r1 to an indirect function [other context table+8] at a0449768 with r0=original key, whose nonzero result is returned and zero maps to -1. This is static flow, not runtime outcome.

## Target a044b3fc and a044b33c

r0=backend, r1=nonzero primary key, r2=nonzero secondary threshold; a044b408 saves threshold in r6. At a044b410/a044b414 it reads [backend+4], +8, +0x10 before null checks, and a044b418 calls a044aaf0 for an equality lookup of the primary key (contract and limits in callback28 evidence). Thus invalid backend may fault before assert. The target checks nonzero backend/key/threshold only after that call; zero branches enter non-returning assertion loops. If primary lookup returns null, a044b508 returns 0xffffffff (-1).

After primary match P, a044b450 calls a044b33c(old parent cursor=[backend+10], old child cursor=[backend+14], P, threshold). b33c reads child head [P+50] and child tail [P+54]. If head null or threshold unsigned < head.word0 it returns null (target then falls back to [P+50]); if head exists and threshold>=head.word0 but tail null it reaches an assert branch. If tail.word0 <= threshold, b33c returns tail. Otherwise, when P equals old parent cursor it requires a nonzero old child cursor, and chooses head if threshold < oldchild.word0, otherwise oldchild; if P differs it returns head. These are starting-point choices, not a proven sortedness invariant.

Starting from returned pointer or fallback [P+50], the target compares threshold with [child+0] unsigned at a044b470. At a044b474 bcs, threshold>=word including equality follows [child+48] at a044b460. First encountered child word strictly greater than threshold is returned and a044b478/a044b47c write P and child to backend+0x10/+0x14. Empty chain or end without such a word returns 0 without those cursor writes. This is a result search parameterized by both primary key and secondary threshold AND changes cursors on the match branch; it is not merely state-only. Return 0 means no qualifying value on the selected traversal, not proof about arbitrary unsorted/corrupt chains. No count/eligibility meaning or global sortedness is claimed. High-bit-set return is interpreted as signed negative by caller.

## Evidence

DcfSlot30.java exported a04495b4, a044b3fc and a044b33c from existing isolated DcfIsolated with -readOnly -noanalysis; functions were transient. slot30-export.txt includes Ghidra decompilation, listings, local references and slot raw. Local xrefs from a noanalysis project are not whole-image coverage. validate.py <output> compared 291 instruction instances with raw, mismatch 0, modes all 0. INITIAL_EXIT=0 GHIDRA_EXIT=0 VALIDATE_EXIT=0; logs, raw-validation.txt and SHA256SUMS.txt retained. No shared GUI, source image, wiki or Git changes.

## Проверка переноса

Исходный документ и артефакты находятся в
`F:\TEMP\opencode\yi-preserved-20261219\storage-dcf-callback30-20261219-182016\`.
Пересчитаны **10/10** файлов manifest без расхождений; SHA-256
`SHA256SUMS.txt`:
`87990e35bc230e9300deb22fec8b09bc02293f32ac5a5b558d257a90a155affe`.
Проверка хешей подтверждает локальную идентичность, не runtime-поведение.

## Переданная независимая raw-сверка

По переданному результату `yi-verifier`: **PASS** для 10/10 хешей
manifest с указанным выше SHA-256, source hash и размера. Проверена
291 instruction instance, mismatch 0, TMode 0. Сверен slot
`0xa078a51c: fcb344a0 → 0xa044b3fc`, bit 0 указателя равен 0;
аргументы и callsite: `0xa0449648: 0920a0e1`,
`0xa044964c: 303096e5`, `0xa0449650: 0500a0e1`,
`0xa0449654: 0410a0e1`, `0xa0449658: 33ff2fe1`. Bit 0 машинной
инструкции не является битом Thumb-указателя. Граница сверки — выбранные
байты и instances, не покрытие, семантика или runtime.
