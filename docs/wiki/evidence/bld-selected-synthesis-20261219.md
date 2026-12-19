# BLD-01: selected ordinary SYS boot

## Scope and status

Source `_part_bld.a9s` SHA-256 `259ed36093252298186c7e39c5f3400ba307f44224aba467ab885da8e1e5cbd7`, 55676 bytes; A32 LE raw mapping `10000000..1000d97b`, offset `VA-10000000`. Ghidra `imageBase=0` is metadata, not map base. Static synthesis of prior evidence, not execution or a claim about all BLD. Inferred structure names and boundaries are provisional.

BLD-01 requires a selected boot path to handoff, input/output map, byte-linked transitions and conditions including opaque boundaries and alternatives. Author analysis: **PARTIAL**, for the single boundary-to-handoff edge noted below. This is separate from final project verification. Opaque calls must return and preserve required registers; successful memory reads/writes and unchanged literals are assumptions, not runtime observations.

## Startup

`10000024/28` reads a CP15 identifier and masks its low two bits. `CMP` at `10000030` controls conditional stack selections at `10000040/44`, `58/5c`, `70/74`, `88/8c`, `a0/a4`, `b8/bc`. Assuming the call `100000c4 -> 10000154` returns preserving r1, `100000cc` selects `100000f4` for zero; nonzero enters the secondary path with an external-memory wait and computed transfer `100000f0`. Its runtime destination and mode are unknown.

On the selected primary path, raw literals at `1000017c/180` give start `10441600` and bound `10442020`; alignment/add yields exclusive end `10442024`. With unchanged literals and successful accesses, `[10441600,10442024)` is cleared by 64 writes of 40 bytes and 9 word writes. `10000138` tests signed remaining >=40; `10000140` skips tail if zero; `1000014c` repeats while signed positive. `10000150 -> 10006a48`. This is not proof of entire BSS or actual writes.

## Initialization and local alternative

The caller at `10006a48..10006b30` makes initialization/diagnostic calls; unknown callees are opaque. At `10006b34`, raw `79edffeb` is A32 `BL 10002120`. Metadata screening found an automatically named function with a disjoint automatically inferred body, insufficient to identify its purpose. **OPAQUE STOP**: no callee internals or decision conditions are inferred; no assertion that it is protective. Subsequent caller descriptions are conditional on normal return, not proof it occurs.

The exported caller block `10006b54` forms `r0=1000c5cc`, calls `100034d4`, then calls `10005a64` with `r0=0`, `100056e0` with `r0=2`, `10006678` with `r0=20`, and `10005838`; if these opaque calls return, `10006b7c..84` returns zero. The other caller block `10006b40..50` calls `10002f18`, `10006708`, `10005a64`, then selector `10006834`; its reachability across the opaque boundary is not established here. It reaches `10006b54` only if control returns to that caller location.

## Selector ordinary conditions

At `10006834..60`, runtime byte `x=[[1000cddc]+4]` is normalized to zero if `x=ff`. Let S be the byte read into r6 at `10006868` after the diagnostic call, and R1/R2/R3/Q4 the binary results of separate calls to `100027b8`. Each call performs separate runtime reads; no equality/stability is assumed. The saved branch alternatives include prior selector guards:

| Address | Taken | Full static condition |
|---|---|---|
| `1000688c` | `100069b0` | S<=2 and R1=1 |
| `100068b0` | `10006a08` | S=3 and R2=1 |
| `100068c8` | `10006a28` | S=3 and R2=0 and R3=0 |
| `100068e0` | `100069d4` | S<=2 and R1=0 and Q4=0 |

False outcomes continue through the later tests subject to prior guards; after the last false outcome execution reaches `100068e4`. The saved evidence supplies instruction bytes, A32 flag-writers and normal-return conditions. No meaning is assigned to external runtime words.

## Selected lookup and boundary

For selected `100069d4`, after opaque calls return preserving r6/r7, `(r0,r1)=(1,1)` at `10006920 -> 10002308`. With runtime `P=[1000cdd8]`, the lookup returns `D=(P+0x48) mod 2^32`. `10006924` reads `W=[D+0x34]`; compare `10006928` feeds `1000692c`: W=0 goes to `100069a0`, W!=0 falls through to `10006930`. Runtime pointer, W, accessibility and mutations by opaque calls remain unknown. Other selector pairs are outside this selected lookup contract.

On the latter continuation, the existing export shows preparation of a runtime word in `[10441fe4]` and the call at `10006960 -> 10002358`. **OPAQUE STOP**: no internals or conditions of that boundary are interpreted. A separately exported secondary-core computed transfer at `100000f0` also depends on runtime memory; neither its actual value nor a runtime handoff is established.

## Remaining edge and evidence

The criterion says *to handoff*. The selected primary path reaches opaque `10002358`, but the connection from that boundary to a concrete primary handoff is not established within the permitted ordinary slice. Assuming opaque returns is allowed, but does not itself establish that edge. This is the single decisive remaining limitation for claiming BLD-01 DONE under the literal wording; no assertion is made that further internal analysis is safe or required. Owner may decide whether an opaque boundary is an accepted endpoint or the plan remains PARTIAL; this is distinct from author analysis and final verification.

Existing primary artifacts, not revalidated here: `F:\TEMP\opencode\yi-preserved-20261219\bld01-ordinary-ledger-20261219-191240\ordinary-full.txt`; sibling directories `bld-startup-clear-20261219`, `bld-10002120-screen-20261219`, `bld-branch-100068b0-20261219`, `bld-branch-100068c8-20261219`, `bld-branch-100068e0-20261219`, `bld-sys-branch-1000692c-20261219`. Source hash/map/counts are prior results, not a new verification. No extra validator, independent review, hash rerun, hardware or target execution was performed for this document.
