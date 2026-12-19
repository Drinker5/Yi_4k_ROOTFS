# RTOS-02: concrete Linux RPC14 source to registered RTOS callback

## Scope and evidence

RTOS isolated DcfIsolated headless `-readOnly -noanalysis`: `rtos-export.txt` and `RtosRpc14.java`; RTOS metadata SHA-256 `38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`, ARM LE, block a0100000..a0824f67, imageBase 0 metadata, offset VA-a0100000. Linux library isolated LiveIpcIsolated read-only headless `linux-export.txt` and `LinuxRpc14Config.java`; library Ghidra metadata SHA-256 `5bf43e501be9bddea62b89724c2fa74fd5251f6a4097f8a279a139f1d37ae090`, Ghidra base 0x10000, not proven runtime base. `GHIDRA_EXIT=0`, `LINUX_GHIDRA_EXIT=0`. Linux addresses are from its ELF/Ghidra context and are not RTOS addresses. Linux app call site is from existing `linux-live-ipc-208fa709108c4792ada79db06f6bff6c/live-selected.txt`, with previous source identity and provenance in [Linux evidence](linux-live-ipc-20261219.md). No hash rerun, independent validator, target execution, HW, device network, shared GUI, Git, wiki or security research. Automatic function boundaries and field names are tentative.

## Concrete emitter, client, argument

The existing Linux liveMediaServer export `live-selected.txt` identifies `FUN_00015bc4` and its `000160d8` indirect local operation. If that operation returns zero (`000160dc/e0`) and `[r7+0x14]==0` (`000160f4/fc`), `00016100` sets r0=1 and `00016104` calls the `AmbaNetFifo_ReportStatus` thunk; it later writes 1 to `[r7+0x14]`. This is a concrete client-side event source under those guards, not proof that command 0x49 or the RTOS encoder caused it. No semantics for the indirect local operation or object ownership are inferred here.

Linux library `AmbaNetFifo_ReportStatus` at `00012e24`: saves input word on stack `00012e30`; obtains/initializes client through `FUN_00011dfc` when needed. `00012e64` sets input pointer, `00012e78` sets procedure 0xe, `00012e6c` output length 4, and `00012e80` calls `ambaipc_clnt_call`; the saved decompile specifies `(client,14,&word,4,&out,4,timeout)`. It attempts the call when it has a client, subject to API/initialization and ordinary return guards. Its own return behavior and RTOS response are not runtime observations.

New read-only `linux-export.txt` resolves the relocated Ghidra literal `00011e50 -> 00024cbc`: successive words `(1,0x10000004,1)` passed by `FUN_00011dfc` through `00011e18..20` to client creation. This gives channel/program/version in the Linux analysis context and matches the RTOS registration; relocation and lower AmbaIPC byte order/framing are not inferred from that match alone.

## RTOS registration and proc14 callback

`a024552c`, on its clear-init-flag path, forms `a0243d48` at `a0245588/94`, stores it as config first word with `a02455a4`, then calls `a04793a0` at `a02455a8`. In `a04793a0`, under nonnull config and clear service-init flag, `a04793e0` loads config[0], `a04793f4` stores it to **[a1a30f08]**. Runtime RAM value, success of initialization and absence of later writers are assumptions. `a0479494` supplies program 0x10000004 and r5=1 supplies version; `a04794bc/d8` forms a0478bac and `a0479540` stores it at table+0x68. Registration is passed to `a03caab4` at `a047955c`.

Prior saved primary worker export `ipc01-netfifo-defaultcfg-20261219/netfifo-export.txt`: `a03cb044/4c/54/58/5c` use positive/in-range procedure and table stride eight; proc14 selects index 13, offset 0x68 -> **a0478bac**, conditional on registration and preserved table. Handler `a0478bc0 043093e5` loads [a1a30f08], `a0478bc8/d0` skips call if null. Otherwise `a0478bd4/d8/dc` forms `(r0=0,r1=[input],r2=0)` and `a0478be0 33ff2fe1` BLX r3. If the selected initialization value remains, target is **a0243d48** and the Linux input word 1 is its r1, assuming successful transport, compatible field representation and no intervening mutation. The handler later returns the callback result in its 4-byte response with descriptor status 0; this is not a delivery guarantee. This slice stops at registered callback invocation and does not repeat other event outcomes.

## Comparison and remaining edge

The selected command-49 start path's composite object field O+0x84 was written from a different config and, under its own guard/preservation assumptions, calls **a021cc7c** with event 0x0200000f/state byte 1. RPC14 instead loads service cell **a1a30f08** and calls **a0243d48** with r1 equal to the RPC input word. These are separate objects, fields, callsites and parameter conventions; direct identity is excluded for the selected registrations. The Linux client-side `ReportStatus(1)` gives a new actual proc14 emitter/caller chain, but there is no proven edge from command49/encoder start to the guarded liveMediaServer call at 00016104. In particular its earlier indirect operation and triggering inputs are not equated to an RTOS encoder event. Transport delivery and asynchronous alternatives remain unobserved, not excluded.

Author RTOS-02 result PARTIAL against the literal writer/reader/targets/conditions criterion for each claimed edge: the concrete unresolved edge is **49-driven encoder/start -> selected Linux liveMediaServer operation/ReportStatus(1)** (or a reproducible exclusion for that specific edge). This source-to-RPC14-to-callback chain alone does not establish that bridge; no global negative claim is made.

## Сохранённые артефакты

Исходный отчёт, exports, скрипты и журналы:
`F:\TEMP\opencode\yi-preserved-20261219\rtos02-rpc14-source-callback-20261219\`.
При переносе новых проверок, пересчёта хешей и ревью не проводилось.
