# RTOS-02: author synthesis of selected static links

## Literal criterion and verdict

| RTOS-02 | PARTIAL | Для выбранной цепочки command `0x49` → encoder → RPC 14 установить или исключить конкретные статические связи косвенных полей. DONE — сохранены writers/readers полей, targets и условия либо воспроизводимый ограниченный контрпример для каждого заявленного ребра. | [Dispatch](rtos-start-dispatch-20261219.md) |
|---|---|---|---|

**Author verdict: PARTIAL**, separate from final verification. A particular indirect field and its direct target are resolved, and direct equivalence to the separate RPC14 callback is excluded for selected registrations. This does not establish or exclude the claimed connecting edge from command-49-driven encoder/start to the Linux operation triggering ReportStatus(1). The direct mismatch is not a counterexample to an asynchronous bridge. Narrowing the selected chain to omit that edge would be unauthorized.

This is a static synthesis of existing exports, not a new Ghidra session, hash rerun, independent review, test or device observation. RTOS marked source metadata SHA-256 `38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`, ARM LE, block `a0100000..a0824f67`, offset VA-a0100000; imageBase=0 is metadata. Linux analysis uses separate ELF/Ghidra imageBase 0x10000; runtime addresses are not established. Normal-return, valid-memory, runtime object identity and preservation assumptions apply; no registration, task selection, callback delivery or DSP start was observed. Inferred names and structure extents are tentative.

## Selected command 0x49 → composite → queued event

| Edge | Writer/reader, target and explicit conditions | Primary evidence |
|---|---|---|
| `0x49` dispatcher | `a0115d84..94` passes command `0x49` through runtime `[a0fb3364]`; `a01135b4/c0/e8` writes `a01282e0` there. If unchanged, table entry `a0128420: a89012a0` selects `a01290a8`, then `a03d4dc4`. Separate command `0x05` table entry `a0128310: 549912a0 -> a0129954`; different indices. | `rtos02-command49-selected-field-20261219/command49-export.txt`; `rtos02-event-10010001-apps-20261219/command5-export.txt` |
| Selected start | One sufficient path has state area base `G=a03d4fc0`, fields `G+0x24=0`, `G+8=0`, relevant state byte zero, and `G+0x28 !=5`; after selected intermediate calls return with required results and state, `a03d2ce8 -> a021e1a0 -> a045c200`. Not all alternatives or a runtime start claim. | `rtos02-command49-selected-field-20261219/command49-export.txt`, `continuation-export.txt` |
| Composite callback | Selected creation `a021d854` writes `a021cc7c` to C+0x48; `a045bee0/beec` transfer it to composite O+0x84 and `a045bf48` publishes O through `a13c8224`. Assuming O/field persists, `a045c288/2b4` reads/calls it after object, mode and element guards with event `0200000f` and state byte 1. | `rtos02-composite-callback-20261219/field-export.txt`, `composite-callback-provenance.md` |
| Event queue | On selected callback state, `a021cd90 -> a01e659c -> a01e656c` constructs message words `[10010001,0,0,x]`; `x` is the result of `a03bc6a0`, whose semantics are not established. `a01e5dc8` sends to queue `a13a2200`. Queue init requests 16-byte elements. Receive/dispatch require successful setup/send/receive, nonnegative filter and message preservation. | `rtos02-composite-callback-20261219/case-export.txt`; `rtos02-event-10010001-route-20261219/event-export.txt`, `consumer-export.txt`, `sources-export.txt` |
| Application dispatch | `a019f8dc` calls `[A[I]+0x28]`; `a01880f8/8144` initialize/register selected entries. With unchanged initial I=0, A[0]+0x28 raw `d00210a0 -> a01002d0`, which returns -1. If separately selected I=1, A[1]+0x28 raw `083811a0 -> a0113808`; event `10010001` reaches its command `0x05`, and with preserved dispatcher pointer selects `a0129954`. Registration alone does not establish runtime I=1; this is not command `0x49`. | `rtos02-app-dispatch-registration-20261219/init-export.txt`, `registration-export.txt`; `rtos02-event-10010001-apps-20261219/apps-export.txt`, `command5-export.txt` |

**Оговорка переноса:** исходный синтез называет четвёртое слово `timestamp`,
но [предыдущее свидетельство маршрута](rtos-event-10010001-route-20261219.md)
устанавливает только возврат `a03bc6a0`, без его семантики. Поэтому выше
используется `x`; timestamp не считается установленным.

## Separate Linux Create → ReportStatus(1) → RTOS RPC14

| Edge | Writer/reader, target and explicit conditions | Primary evidence |
|---|---|---|
| Linux local operation and guard | `FUN_00015790` initializes L+0x14=0 on the selected fresh-object path. In `FUN_00015bc4`, `000160d8` calls node+0xc; selected nodes map key 0 to `00016a44` and key 1 to `00016c7c`. Both selected operations call GetDefaultCFG and Create. Under ordinary return, GetDefaultCFG=0 and nonzero Create result, operation returns 0. `000160dc/fc` requires that zero and L+0x14=0; `00016104: 55efffeb` calls ReportStatus(1), and `0001610c` sets the flag without testing ReportStatus's return. The shown local guard does not check delivered frame or DSP start. | `rtos02-linux-reportstatus-guard-20261219/guard-export.txt`, `nodes-export.txt`, `operations-full-export.txt`, `library-export.txt` |
| Linux emitter | `AmbaNetFifo_ReportStatus` sends proc 14 with four-byte input and output via an AmbaIPC client configured in the analyzed library as `(channel=1, program=10000004, version=1)`. Transport representation and delivery remain assumptions. | `rtos02-rpc14-source-callback-20261219/linux-export.txt` and earlier Linux app export |
| RTOS callback | Selected init `a024552c -> a04793a0` stores `a0243d48` in service cell `a1a30f08`; RPC registration installs `a0478bac` in slot +0x68. Proc14 indexes slot 13; `a0478bc0/be0` reads the service cell and calls it with r1=input word when nonzero. Requires registration, preserved cell/table, valid compatible input and delivery. | `rtos02-rpc14-source-callback-20261219/rtos-export.txt`; `ipc01-netfifo-defaultcfg-20261219/netfifo-export.txt` |

The selected composite field **O+0x84 → a021cc7c** and RPC service cell **a1a30f08 → a0243d48** have different owners, writers, readers, targets and argument conventions. They cannot be treated as the same direct field/target on these registrations. This direct attribution is excluded; neither a global absence of a connection nor absence of another writer is proved.

## Smallest actual gap

The unestablished edge is the provenance/trigger between the command-49-driven encoder/start side and the selected Linux Create operation's track metadata/trigger leading to `00016104 ReportStatus(1)`, or a reproducible counterexample excluding that particular bridge. The Linux selected track field +0x10 is consumed by Create, but these artifacts do not show it was produced by the selected command-49 path or that command-49 state caused the client operation. The local Create guard's lack of a direct DSP-start check is not proof of upstream independence. Do not equate transport delivery, separate events, distinct callback identities or a lack of a local check with a complete counterexample.

All referenced artifact directories are beneath `F:\TEMP\opencode\yi-preserved-20261219`. Source/hash/mapping statements above are previously recorded metadata, not new verification. The original source is `rtos02-author-synthesis-20261219\rtos02-author-synthesis.md`. No new tests, review, hash rerun, device or target execution was performed for this transfer.
