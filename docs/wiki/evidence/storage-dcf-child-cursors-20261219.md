# DCF child-removal helper: bounded functional cursor transitions

Source F:\TEMP\opencode\yi-preserved-20261219\yi-localbusy-v2-2749r-marked.a9s SHA256 38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9 size 7491432; raw mapping a0100000..a0824f67, offset=VA-a0100000. Ghidra imageBase=0 is metadata, not block base. ARM:LE:32:v7, TMode=0 for exported instructions. No execution, hardware or network.

## Caller and preconditions

In a044c134, P is current primary object, backend is held in r9. At a044c170 it loads [P+50]; a044c174 tests zero; only nonzero reaches the loop at a044c184. a044c184 first saves current child C+48 to r11 for the caller's next iteration. At a044c178/17c it forms &backend+10 and &backend+14. At a044c188 r0=&backend+10, a044c190 r1=&backend+14, a044c198 r2=P; r3 is C; stack args are callback a044a884 and filter, set at a044c18c/194; a044c19c BL a044a8e4. On return caller continues from saved C.next. Inputs/calling convention are code-derived; public key/protocol semantics and full layout are unknown.

Valid-behavior preconditions: nonnull live backend, parent and child objects; pointer arguments point to writable words; parent+50/head and +54/tail and child+44/prev,+48/next form a finite consistent child chain; child sibling links are valid; memory for predicate and filter is valid; callback completes and no concurrent mutation. Backend cursor values, if compared or traversed, refer to live structures under the surrounding protocol. These preconditions are a bounded functional model, not proven global invariant or ownership contract.

## Selection and child changes

Helper first iterates the additional C+50 sibling chain, calling callback with (sibling+4,filter); nonzero unlinks and recycles the sibling, increments local result. It then calls callback on (C+4,filter); zero leaves C itself, nonzero selects it. Callback is a044a884 on this call path, but its two library callees are not independently typed; raw condition after their zero comparison checks byte zero, slash or backslash. Do not equate predicate result with a fully verified filename/protocol meaning.

If selected C has a remaining C+50 sibling S, S replaces C in the child +44/+48 chain; P+50 or P+54 is changed to S when C was that endpoint. If selected C has no sibling, nonnull prev.next and next.prev are joined; P+50=C.next when C was head, P+54=C.prev when C was tail. Removed nodes are placed in runtime free-list headed at [a1966018], through their +48 field. This is observed storage movement, not an ownership guarantee. The helper returns the number of nodes it recycled in its invocation, including selected siblings and possibly C; this caller does not use the return value.

## Complete cursor writes for this helper invocation

Let CP=*[r0] = backend+10 and CC=*[r1] = backend+14 on entry to the relevant branch; P=r2, C=r3. Comparisons are pointer equality. The addresses below are literal ARM instructions in the isolated export, not inferred offsets.

1. Selected C with surviving sibling S=C+50: if CC==C, a044aa20 loads S and a044aa24 (00308ae5) writes CC=S. There is no P==CP comparison on this promotion branch. No CP write here.
2. Selected C with NO surviving sibling: if P==CP AND C==CC, and C!=[P+54], a044aa9c loads C+48 and a044aaa0 (00308a15, STRNE) writes CC=C.next. CP remains unchanged.
3. Same double equality but C==[P+54]: a044aab8 (002081e5) writes CP=0, a044aabc (00208ae5) writes CC=0. It follows P+48 and tests each subsequent parent's +50; on the first nonnull head H, a044aae4 (003081e5) writes CP=that parent and a044aae8 (00208ae5) writes CC=H. If none, both remain zero.
4. If predicate for C is zero, or no-sibling branch does not meet the two pointer equalities, no cursor word is written by that branch. Sibling-only recycling also does not write cursor words.

Do not confuse a044aa0c (108083e5), which writes removed node to runtime free-list [a1966018], with a backend+10 cursor write; the base register differs. Child endpoint stores at a044a9dc/a9ec and a044aa68/aa78 use P, not the backend. These statements cover this helper only and do not assert all cursor lifecycle or primary ownership behavior.

## Reproduction

DcfChildCursor.java exports a044c134, a044a8e4 and a044a884 in existing isolated DcfIsolated with -readOnly -noanalysis; functions were transient. child-export.txt contains decompilation, listings and local xrefs. validate.py <output> checked SHA, raw mapping, all 294 exported instruction instances, mismatch 0, modes 0, and listed exact bytes for each cursor store and caller arguments. GHIDRA_EXIT=0 VALIDATE_EXIT=0; raw-validation.txt, logs and SHA256SUMS.txt retained. No shared GUI, source image, wiki, Git or camera changes.

## Проверка переноса

Исходный документ и артефакты находятся в
`F:\TEMP\opencode\yi-preserved-20261219\storage-dcf-child-cursors-20261219-183742\`.
Пересчитаны **9/9** файлов manifest без расхождений; SHA-256
`SHA256SUMS.txt`:
`47ee75dc930ddf3e7386f8fa2cdfe99cd4ce29f71953160bbe2f814dfd5d83c3`.
Проверка хешей подтверждает локальную идентичность, не runtime-поведение.

## Переданная независимая raw-сверка

По переданному результату `yi-verifier`: **PASS** для 9/9 хешей manifest
с указанным выше SHA-256, source hash и размера. Проверены 294 instruction
instances, mismatch 0, TMode 0. Сверены raw writes
`0xa044aa24: 00308ae5`, `0xa044aaa0: 00308a15`,
`0xa044aab8: 002081e5`, `0xa044aabc: 00208ae5`; call
`0xa044c19c: d0f9ffeb` имеет BL target `0xa044a8e4`.
Граница сверки — байты, instances и BL, не guards или runtime.
