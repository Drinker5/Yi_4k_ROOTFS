# RTOS-02: Linux local operation before ReportStatus(1)

## Identity and evidence

Linux `liveMediaServer` Ghidra metadata SHA-256 `12ea459be057d8de91b5620495a63fee7bd12818cef4a43a6a8a48e0decbe916`; `libambanetfifo.so.1` Ghidra metadata SHA-256 `5bf43e501be9bddea62b89724c2fa74fd5251f6a4097f8a279a139f1d37ae090`. Ghidra addresses use analysis image base 0x10000; these are not proven runtime addresses. Both analyzed read-only/noanalysis in existing isolated LiveIpcIsolated project. `guard-export.txt`, `writers-export.txt`, `list-export.txt`, `nodes-export.txt`, `operations-full-export.txt`, `library-export.txt`, scripts and logs retained. All corresponding headless exits 0. First `operations-export.txt` could not find existing functions at target addresses; `operations-full-export.txt` creates transient functions and both decompile successfully. No hash rerun, independent validation, execution, HW, device network, shared GUI, Git, wiki or protection research.

## Object and local flag provenance

`FUN_00015790` has a fresh-instance branch when its output slot is zero. It allocates 0x48 bytes, initializes the selected NetFifo client and related local setup, and on the successful allocation/normal-return path `000159c4` writes the allocated object pointer to the output slot and `000159c8 141085e5` writes zero to object+0x14. Call the object L. Some intermediate opaque/external calls and later writers may affect state; no runtime lifetime is proven.

For one caller, `FUN_00013728` saves its param3 in parent+0x60 and calls `FUN_00015bc4(parent[0x18], &local_config, parent+0x64)` at `00013834`; `param_4==0` produces local_config word0=0, whereas the other chosen branch sets word0=1 after additional setup returns normally. The other caller `FUN_00014390` is also exported. Under the assumption parent[0x18] is the same successfully initialized L, r7 in `FUN_00015bc4` is L. This cross-call object identity is an explicit condition, not a runtime observation.

## Resolve the indirect operation

`00015ec4` loads global list state via literal `000161d4 -> 00081488`. `00015ed0` starts at list-state+4 and searches nodes whose word+8 equals local_config word0; the selected node is saved at new record+0x18. Registration in `FUN_00015790`, on its list-init branch, links the static nodes from literals `00015a18 -> 0007cb48` and `00015a20 -> 0007cb74` in that list. Relocated Ghidra DATA `nodes-export.txt` gives:

| Node | key at +8 | operation pointer at +0xc | string evidence |
|---|---:|---|---|
| 0007cb48 | 0 | 00016a44 | `live_fifo_create` in operation decompile |
| 0007cb74 | 1 | 00016c7c | `playback_fifo_create` in operation decompile |

For the selected registered node, no list/entry mutation before use, and matching key 0 or 1, `00015fd8/e4` loads its +0xc into r4. `000160a8..d4` initializes a 12-byte call argument block B: B+4=[L+0x18], B+8 points to the selected track record on the caller's stack. At `000160d0` r0=new_record+0x1c, `000160c8` r1=B; `000160d8 34ff2fe1` BLX r4 invokes the concrete node operation. The selected track comes from prior traversal in `FUN_00015bc4`; its field +0x10 must be nonzero at `00015e0c/14`. These are functional inputs, not proof of actual media production.

## What returns zero

The Ghidra exports show both functions `00016a44` and `00016c7c` use the same relevant shape. For the live node `00016a70..7c` calls `AmbaNetFifo_GetDefaultCFG`, saves its r0 in r8, and continues if nonnegative. It prepares the 28-byte frontend config: config+0=`[track+0x10]`, +4=0x100, +8=1, +0xc=`[B+4]` (`00016aa8..c8`). `00016ad0/d4` calls `AmbaNetFifo_Create`, and `00016ae0` stores its returned word at operation-object+0x24; zero is the non-success branch, while a nonzero result takes the ordinary continuation. `00016bd8 0800a0e1` returns saved r8. The playback node `00016c7c` has the analogous GetDefaultCFG/Create path (`00016ca8..b8` and later); its separate label does not prove a running stream.

`library-export.txt` shows the selected GetDefaultCFG API returns 0 on its normal completion, with an existing error-continuation caveat documented in the Linux RPC ledger. Hence on the selected live or playback path: GetDefaultCFG returns 0, Create returns a nonzero word, and intervening calls return normally -> node operation returns 0. The return is not the Create handle itself; it is the saved GetDefaultCFG result on that successful branch. It does not show encoder startup or delivered data.

## ReportStatus guard

Back in `FUN_00015bc4`, `000160dc 000050e3` CMP r0,#0 and `000160e0 0300000a` BEQ select continuation only on node-operation result zero. `000160f4 140097e5` reads L+0x14; `000160f8` compares zero and `000160fc` skips reporting when nonzero. If zero, `00016100` sets argument 1 and `00016104 55efffeb` calls the `AmbaNetFifo_ReportStatus` thunk; after it returns, `00016108/0c` write 1 to L+0x14 without checking its returned value. The exact raw bytes and full instruction context are in guard-export.txt. This is a one-shot flag in the observed object path, not proof of successful RPC delivery.

The local operation directly includes a NetFifo Create request and uses selected track metadata. It has no direct instruction requiring observed encoder/DSP start or a delivered frame before ReportStatus(1) on the shown path. This is a bounded local dependency result only: track metadata, transport and Create may have upstream prerequisites; no asynchronous bridge from command 0x49 is ruled out. RPC14 registration was not reanalyzed. RTOS-02 remains PARTIAL: actual relation of the selected Linux Create inputs/trigger to command-49 encoder state remains unproved.

## Сохранённые артефакты

Исходный отчёт, exports, скрипты и журналы:
`F:\TEMP\opencode\yi-preserved-20261219\rtos02-linux-reportstatus-guard-20261219\`.
Временные функции создавались в памяти read-only прохода, не в общем GUI.
При переносе новых проверок, пересчёта хешей и ревью не проводилось.
