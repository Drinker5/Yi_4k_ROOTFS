# DCF backend primary-node insertion, bounded writer

Source F:\TEMP\opencode\yi-preserved-20261219\yi-localbusy-v2-2749r-marked.a9s SHA256 38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9 size 7491432; raw mapping a0100000..a0824f67, offset=VA-a0100000. Ghidra imageBase=0 is metadata, not block base. ARM:LE:32:v7, TMode=0 for exported instructions. No execution, hardware or network.

## Identity and caller

For previously established conditional backend table a078a4ec, slot+8 address a078a4f4 is raw e8ba44a0 -> a044bae8; bit0=0. a0448988 requires context, key and data pointer nonzero, succeeds on its lock call, loads [context+4] at a04489c0 then vptr [backend] a04489cc; a04489d8 r2=data, a04489dc ldr slot+8, a04489e0 r1=key, a04489e4 blx r3 with r0=backend. Thus under retained table and valid data, dispatch reaches a044bae8. The writer uses the same backend+4/head, +8/tail, +0xc/cursor and node+44/+48 as previously documented slot20. It is not proof of actual runtime dispatch or every writer.

## Writer and allocator

Inputs r0 backend, r1 nonzero key, r2 nonzero input pointer. a044baf8 calls a044b788 before null checks; its start-selection logic is documented in callback20 evidence, including prerequisite of valid cursor/head/tail. Null backend may fault before assert. a044ba70 is the selected direct allocator: movw/movt at a044ba70/a044ba78 form a1966008; [a1966008+0xc] at a044ba7c is a free-list pointer in runtime RAM (a1966014, outside raw). On nonzero pointer it takes free.next from node+0x48, writes input key to node+0, invokes a 0x40-byte copy with destination node+4, clears byte node+43 and words +4c/+50/+54; returns node. On null it returns null. Writer returns -1 on allocation failure and 0 on new insertion. We do not infer allocator initialization or runtime availability.

Writer compares node+0 to input with equality first a044bb3c/a044bb40. If unequal, a044bb24 cmp r6,r3 / a044bb28 bcc is unsigned key<node.key. If smaller, allocate and insert immediately before current; if larger, follow current+0x48. On list exhaustion it allocates and appends. For equal key, it traverses +0x4c siblings and calls a04f9744 on input pointer and node+4: a zero comparator result returns -1; after all nonzero comparisons it allocates same-key node and links at sibling+0x4c, returns 0. Exact comparator semantics are not independently analyzed. Equal-key sibling path does not add another primary +44/+48 chain entry.

Append evidence: a044bbe8 48008315 conditionally writes new to oldTail+48; a044bbf0 482080e5 new+48=0; a044bbf4 443080e5 new+44=oldTail; a044bbfc/ a044bc00 update backend+8 and +c; a044bc08 updates backend+4 if previously empty. Before-current evidence: a044bc38 updates head if current=head, otherwise a044bc3c 48308215 writes previous+48=new; a044bc44 484083e5 new+48=current; a044bc48 442083e5 new+44=previous; a044bc4c 443084e5 current+44=new; a044bc50 backend+0xc=new. A consistent list requires current.prev valid when current != head.

## Bounded preservation

Precondition: finite acyclic primary chain, word0 keys strictly increasing unsigned, correct backend head/tail and reciprocal prev/next links, cursor null or a valid member, no concurrent mutation, selected helper behaves as documented, and allocator yields a fresh disjoint node with valid input/copy. If an unequal key is inserted before first visited greater node, helper selects head or a node with key<=input, and the forward scan visits successive nodes until first greater; existing predecessor is < input and successor > input. Append occurs only after no greater/equal visited, so old tail < input; empty list is trivial. The link/head/tail updates above preserve these properties. Equal key takes sibling path and leaves the primary chain unchanged. Comparator-zero rejection and allocator failure do not splice into primary chain. This is a conditional proof for this writer, not a global invariant: other writers/deletes, synchronization and all runtime state remain outside scope. An assertion or fault is not an ordinary error return.

## Evidence

DcfInsert.java and DcfInsertCaller.java run existing isolated DcfIsolated with -readOnly -noanalysis; functions were transient. writer-export.txt contains writer and a044ba70 decompilation/disassembly/xrefs; caller-export.txt contains caller. Slot and instruction bytes verified in raw-validation.txt by validate.py: 148+97=245 instruction instances, mismatch 0, modes 0. Search, both headless passes and validation exits 0; see exit.txt and SHA256SUMS.txt. Candidate and xref searches are bounded and not whole-image coverage. No source image, shared GUI, wiki or Git changes.

## Проверка переноса

Исходный документ и артефакты находятся в
`F:\TEMP\opencode\yi-preserved-20261219\storage-dcf-insert-20261219-182518\`.
Пересчитаны **17/17** файлов manifest без расхождений; SHA-256
`SHA256SUMS.txt`:
`409f8fdbe55c7a92dc1b2688817cf5bb709f3a881bc23b2e0a4e9cf87b053015`.
Проверка хешей подтверждает локальную идентичность, не runtime-поведение.

## Переданная независимая raw-сверка

По переданному результату `yi-verifier`: **PASS** для 17/17 хешей
manifest с указанным выше SHA-256, source hash и размера. Проверены 148
instruction instances writer и 97 caller: всего 245, mismatch 0, TMode 0.
Сверены slot `0xa078a4f4: e8ba44a0 → 0xa044bae8` и raw stores:
`0xa044bbe8: 48008315`, `0xa044bbf0: 482080e5`,
`0xa044bbf4: 443080e5`, `0xa044bc44: 484083e5`,
`0xa044bc48: 442083e5`, `0xa044bc4c: 443084e5`.
Граница сверки — байты, не семантика, доказательство порядка или runtime.
