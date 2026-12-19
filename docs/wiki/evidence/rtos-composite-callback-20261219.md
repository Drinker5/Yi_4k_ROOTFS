# RTOS-02: selected composite +0x84 callback provenance

## Scope and identity

Read-only headless `-readOnly -noanalysis` exports `field-export.txt` and `case-export.txt` from isolated DcfIsolated; scripts `RtosCompositeField.java` and `RtosCompositeCase.java`, Ghidra logs and `exit.txt` retained. Program metadata: marked RTOS SHA-256 `38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`, ARM LE, block `a0100000..a0824f67`, imageBase 0 is metadata, file offset VA-a0100000. `GHIDRA_EXIT=0`, `CASE_GHIDRA_EXIT=0`; requested functions decompile successfully. No hash rerun, independent raw validator, runtime execution, hardware, device network, shared GUI, Git, wiki or protection research. Some Ghidra automatic bodies overlap or are disjoint owing to jumps; listings, not automatic function boundaries, anchor claims.

## Writer: config callback to composite object

Selected initialization path in `a021d274`: `a021d2f0 b0508de2` gives r5=sp+0xb0, denoted config C. `a021d83c 7c3c0ce3` / `a021d844 21304ae3` form r3=`a021cc7c`; `a021d854 f8308de5` stores it to [sp+0xf8]=C+0x48. `a021d84c 0500a0e1` passes C in r0; `a021d840/850` form r1=`a13c8224`, and `a021d85c c9d406eb` calls `a03d2b88`. This is the selected branch, not every possible create.

`a03d2b88` conditionally tail-branches at `a03d2b98` to `a045be3c` when its checked runtime word differs from 6. In `a045be3c`, r5=C and r4=output pointer. On an available-slot path, let B=pool base + index*0x88 (`a045beb8..bec8`). `a045bedc` and `a045bee8` compute O=B+0x38 in r12. `a045bee0 489095e5` loads [C+0x48], `a045beec bc9080e5` stores it to B+0xbc = O+0x84. `a045bf40` writes O at [B+0x38]=[O], and `a045bf48 00c084e5` writes O through output pointer `a13c8224`. Thus this selected successful creation sets [O+0x84]=`a021cc7c`; it is not an assertion about other objects, other writers or runtime memory.

## Reader, indirect target and event

`a021e1c0/c8/cc` form a13c8224 and load its word; `a021e1d0 0af808eb` calls `a045c200` with r1=0x80000000. Assuming this is the same O and required init/calls return, `a045c224` reads [handle], and its object-byte +5 must equal 1 (`a045c228/230`). Mode and element traversal have their own guards/returns; on a path reaching `a045c288`, `84c095e5` loads [O+0x84] to r12. `a045c298/29c` skips callback if zero; otherwise `a045c2a4/b0` form r1=0x0200000f, `a045c2a8` sets r0=O, `a045c2ac` writes state byte 1 at sp+7 and sets r2 to that byte, and `a045c2b4 3cff2fe1` BLX r12. If the selected writer value is preserved, the indirect target is `a021cc7c`, not inferred merely from a Ghidra indirect-call label.

At that target, `a021cc7c/80` form 0x0200000f; `a021cc84/88` compare incoming event and branch on equality. In that case `a021ccb0` reads the byte at r2; `a021ccb8..c0` dispatches on it. Raw DATA window in `case-export.txt` at a021ccc8 begins `98ce21a064cd21a0...`: index 1 is the A32 address `a021cd64`. For state byte 1 the selected case, after its logging call returns, forms `r0=0x10010001`, `r1=r2=0` at `a021cd80..8c` and calls `a01e659c` at `a021cd90 0126ffeb`. This is an observed static sender argument, not proof of delivery or of later effects.

## Distinguishing conclusion and remaining edge

For this particular initialized O, under successful creation, same-handle selection, preserved [O+0x84], valid state pointer, mode/element guards and normal returning calls, the composite indirect callback is **a021cc7c**. It is not the separately registered NetFifo/RPC14 callback `a0243d48`: the values and owning fields differ. The direct branch described here sends 0x10010001, not the separate callback's 0xd8200001. This excludes equating these two direct callback identities or events on this selected path; it does not exclude an indirect/asynchronous connection through unexamined sender or other writers.

The command-0x49-to-start association is the previously documented conditional dispatch, not re-proven by these two exports. No edge from this event sender to RPC14 registration/invocation is established. RTOS-02 author result: **one field chain resolved, whole criterion PARTIAL**, because the terminal edge from this selected callback/event to RPC14 is not proven or excluded. No target execution, actual registration, task state or event delivery is claimed.

## Сохранённые артефакты

Исходный отчёт, exports, скрипты и журналы:
`F:\TEMP\opencode\yi-preserved-20261219\rtos02-composite-callback-20261219\`.
При переносе новых проверок, пересчёта хешей и ревью не проводилось.
