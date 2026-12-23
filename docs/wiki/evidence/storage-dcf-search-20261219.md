# DCF bounded next-ID search gate and keyed pending-list lookup

Source raw SHA256 38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9, 7491432 bytes, mapped raw bytes to a0100000..a0824f67; offset=VA-a0100000. In isolated BinaryLoader project actual MIN=a0100000/MAX=a0824f67 while Ghidra imageBase is 00000000: do not confuse imageBase with mapped block start. ARM:LE:32:v7, inspected instructions TMode=0. No device or target execution.

## Selected DCF operation and one direct callee

At a04495b4, a04495dc movw r1,0xb8e8 and a04495e0 movt r1,0xa061 resolve to string a061b8e8 AmpDCF_GetNextIdFromTable. String a061bb30 identifies internal Impl; names are diagnostic strings, not source symbols. Inputs: r0 context, r1 nonzero starting key, r2 nonzero opaque parameter passed to slot+0x30. Null input reaches assert/non-return path. Acquisition of object a1965e88 using timeout 30000 at a0449604 must return zero, otherwise function returns -1. Note a044961c loads [r5] BEFORE a0449620 checks r5==0: the theoretical assert is not a guaranteed safe null-pointer recovery.

At a044963c and a044968c the operation calls a0447e94 with r0=context,r1=current key. Its diagnostic string at a061b968 is AmpDCF_WaitReady, established by movw/movt a0447f90/a0447f94. If helper returns nonzero, outer operation exits -1. Assuming valid nested pointers [context+4]=backend, [backend]=table, [context]=other table, initial indirect call table+0x30 receives backend,key,r2; negative result -> -1; positive -> `[other table+8](key,result)`, whose nonzero return is outer result, zero -> -1; zero -> call `[table+0x20](backend,key)`. That callback's negative return -> -1, zero -> 0; positive becomes next key, passes WaitReady and then `[table+0x28](backend,key)`, with negative -> -1 and nonnegative cycling through positive/zero cases. Exact callback implementations and key semantics are not established. After acquired path, outer invokes release a03bc498 and returns saved result; return of release not checked. Null and corruption may fault; no universal error contract.

## Keyed list in WaitReady

r0/context and r1/key must be nonzero; null reaches non-returning assertion path. At a0447eb0/a0447eb4 constant r5=a1965e84, then a0447eb8 reads [r5+0x170] = pointer at runtime address a1965ff4 (outside source mapped bytes). It follows node+0. Compare node+4 == context at a0447ed4-dc, node+0xc byte == 1 at a0447ee0-e8, node+8 == key at a0447eec-f4. If any differs advance to next; if head or next is zero, a0447f80 returns zero. Thus empty list or complete no-match is not an error. On a triple match, clear/signal helper a03bc4f0(event address), release a03bc498(mutex), wait a03bc4ac(event,0x10000,3,&stack,30000), reacquire a03bc46c(mutex,30000), each checked for nonzero failure -> -1, then rescan. The semantics of the external functions are inferred from call pattern, not independently proven; no timing guarantee and no runtime state claim. The matching node itself is not returned; a match does not immediately yield a cache hit, but enters the wait/rescan branch. Literal words: [a0448058]=a1965ef0; [a044805c]=a1965e88; [a044986c]=a1965e88. RAM contents are not in source image.

This is a demonstrated DCF key-comparison search for a pending/matching record gating next-ID table navigation, not proof that the list is a persistent cache or that matching means a successful file lookup. This is a new bounded contract, not full DCF or runtime behavior.

## Evidence

DcfBound.java ran in separate DcfIsolated project with -readOnly -noanalysis; functions were created transiently only. bounded.txt contains decompilation, listings, local references and literals; validate.py/raw-validation.txt compare 287 instruction instances with raw, 0 mismatches. First attempt to use existing MarkedRTOS project failed with LockException and exit 1; separate-project import, bounded export and raw validation exit 0. See exit.txt, logs, SHA256SUMS.txt. Exact headless process: analyzeHeadless Z:\opencode\storage-dcf-search-20261219 DcfIsolated -process yi-localbusy-v2-2749r-marked.a9s -readOnly -noanalysis -scriptPath <out> -postScript DcfBound.java <out>\bounded.txt. No changes to shared GUI or project; no Wiki publication.

## Проверка переноса

Исходный документ и артефакты находятся в
`F:\TEMP\opencode\yi-preserved-20261219\storage-dcf-search-20261219-180113\`,
не рядом с этой копией. Пересчитаны **24/24** файла manifest без
расхождений; SHA-256 `SHA256SUMS.txt`:
`07158c38139b0894c576091e11894873f53686969c465519d0a0cd3d20dd93b4`.
Проверка хешей подтверждает локальную идентичность, не runtime-поведение.

## Переданная независимая raw-сверка

По переданному результату `yi-verifier`: **PASS** для 24/24 хешей
manifest с указанным выше SHA-256, а также source hash и размера.
Сопоставлены 287 instruction instances, mismatch 0;
`validation.log` совпадает с `raw-validation.txt`.
Raw `0xa044963c=14faffeb` и `0xa044968c=00faffeb` дают BL target
`0xa0447e94`; literals `0xa0448058=f05e96a1 → 0xa1965ef0` и
`0xa044805c=885e96a1 → 0xa1965e88`.
Это независимая сверка байтов, не ревью guards или семантики.
