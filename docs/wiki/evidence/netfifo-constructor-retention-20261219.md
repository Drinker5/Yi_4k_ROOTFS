# IPC-01: selected FIFO create retention edge

## Evidence and bounds

`NetfifoConstructor.java` exports constructor `a04509dc..a04514db` and caller `a0478820..a0478937` from isolated DcfIsolated with `-readOnly -noanalysis`: `constructor-export.txt` contains decompilation and instruction bytes; `GHIDRA_EXIT=0` and both `DECOMPILE_OK=true`. Program metadata gives marked RTOS SHA-256 `38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`, ARM LE, block a0100000..a0824f67, Ghidra imageBase=0 is metadata, offset VA-a0100000. No new hash, raw validator, emulator, runtime/HW, network, Git, wiki or security research. Automatic Ghidra body and object labels are analysis aids, not exact structure-boundary proofs. This is one ordinary successful constructor slice, not complete release protocol or all execution paths.

## Caller argument and callback rebinding

Proc2 entry input P=r0 (`a0478828` copies to r4). Local C=sp+8 (`a047882c` and `a04788c4`); P+8 is loaded into r9 at `a0478858` and stored to C+8 at `a0478884` (actual stack offset sp+0x10). P+0xc is tested at `a047889c/a8`: nonzero selects `a0479158` via `a04788b4/b8` and stores it at sp+0x14 (`a04788d0`); zero stores zero there (`a04788c0`). Therefore actual **C+0xc**, not C+0x14, is the rebound callback value. The original P+0xc is not saved as that callback; it controls selection. `a04788cc` sets r1=sp+4, and `a04788e8` calls `a04509dc(C,&local_handle)`.

## Constructor selection and retained reference

Constructor `a04509e4/e8` reads C+0xc and preserves C in r7; the ordinary successful path requires that callback word nonzero (`a04509f0/f4`). `a04509f8` loads C+8, `a0450a04/08` uses its zero/nonzero value to select a pool path. The selected virtual-style nonzero case scans records starting from runtime pool `[a1966194]`, stride 0xf8: `a0450b00..18` computes object H in r4 and checks slot availability with opaque lock calls (`a0450b24/38`); normal returns and valid objects are assumptions. It searches a separate pool from `[a1966190]` in 0xf8 steps at `a045104c..1080`, comparing C+0 with candidate+8. On a match, `a0451088` stores **candidate pointer into H+0x10**. Thus C+8 is tested as a mode/selection value; this observed path does not store the original C+8 word as the base pointer. The retained base reference is the independently found matching candidate pointer, conditional on identifier match, valid pools, locks and successful continuation. Zero C+8 selects the other pool and at `a0450b68` writes zero to H+0x10. The candidate pointee's independent ownership and lifetime are not established.

## Direct config-to-object writes

In the common post-selection straight-line section, r7=C, r4=H. These are explicit field writes, not an 88-byte memcpy. In `a0450bc4..0c0c` seven 32-bit words plus one byte (29 bytes total) are directly loaded from C and stored to H:

| C source | H destination | instruction pair | Meaning bound |
|---|---|---|---|
| +0x00, 4B | +0x08 | a0450bc4/bc8 | identifier value |
| +0x0c, 4B | +0xa4 | a0450bcc/bd0 | rebound local callback, `a0479158` on selected proc2 path |
| +0x1c, 1B | +0xb0 | a0450bd4/bd8 | byte, type unknown |
| +0x20, 4B | +0xb8 | a0450bdc/be0 | value, type unknown |
| +0x24, 4B | +0xbc | a0450be4/be8 | value, type unknown |
| +0x10, 4B | +0xa8 | a0450bec/bf0 | value, type unknown |
| +0x14, 4B | +0xac | a0450bf4/c00 | value, type unknown |
| +0x28, 4B | +0xc8 | a0450c04/c0c | value, type unknown |

Separately `a0450c10..30` reads C+4: if nonzero, its value is stored at H+0x88; on an alternate path it may derive the value from base object+0x88. `a0450c28/34/38` also stores its left-shift-by-5 at H+0x84. Other conditional C reads/writes occur elsewhere in the exported large function; the 29-byte count is this common direct-copy section only, not a claim that the constructor consumes or retains only 29 of 88 bytes. No whole-C copy is visible in that section; downstream calls and conditional work are not exhaustively audited.

## Object and handle provenance

`a0450bbc` stores H in an indexed global pointer table based at `a196608c`; `a0450bc0` stores H at H+4 and `a0450bc8` stores identifier at H+8. On the normal successful path `a0450d0c/14` retrieves the saved output pointer and stores H through it, `a0450d18/20` call opaque unlock helpers, and `a0450d24` returns status 0. Assuming those calls return and the caller's stack remains valid, proc2 success path `a047891c` loads the handle word from sp+4 and `a0478928` writes it to its reply buffer. Thus the RTOS reply word is the selected object address H on this path, not the C stack address and not the original Linux identifier. This establishes a static retained reference and returned identity, not ownership transfer, persistence duration, asynchronous callback invocation or release behavior.

For success the chosen C+0xc callback and matching base candidate must exist where required, slot/lock/allocation operations succeed and all opaque calls return while preserving needed state. `a029a7d8` and other allocation/lock behavior remain opaque; the direct config stores above are inline, so no additional callee is needed to establish those stores. No timing, resource failure, invalid-object behavior, complete callback protocol or release analysis is claimed. IPC-01 overall remains PARTIAL.

## Сохранённые артефакты

Исходный отчёт и export:
`F:\TEMP\opencode\yi-preserved-20261219\ipc01-fifo-constructor-20261219\`.
Это перенос авторского результата; новые проверка, пересчёт хеша и
исполнение target не выполнялись.
