# RTOS-02: command 0x49 in the selected dispatcher

## Scope and namespace

Ghidra bounded pseudo-instruction exports `command49-export.txt` and `continuation-export.txt` were produced by the accompanying scripts in isolated DcfIsolated with `-readOnly -noanalysis`; both headless exits 0. Program metadata: marked RTOS SHA-256 `38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`, ARM LE, block a0100000..a0824f67; imageBase=0 is metadata, file offset VA-a0100000. No new hash, independent validator, target execution, HW, device network, shared GUI, Git, wiki or protection research. Pseudo windows are instruction evidence, not definitive function bodies. Existing decompiled field-writer/reader evidence is in sibling `rtos02-composite-callback-20261219/field-export.txt`.

The prior event callback `a0113808` uses the ordinary application event namespace. Its saved instruction export shows for event 0xe2001005 `a0115d84..94` forms command r0=0x49 and invokes `[a0fb334c+0x18]` via BLX. In the same callback, the distinct event 0x10010001 selects command 0x05 via the same runtime field. `a0113594` writes a01282e0 to that field (`a01135b4/c0/e8`, previous `command5-export.txt`). Therefore they are two command values in the **same dispatcher**, conditional on that initializer having run and the runtime pointer being unchanged; the event IDs and command values are not interchangeable. This does not imply any runtime event has been delivered.

## Table targets

`a01282f0 960050e3` CMP r0,#0x96 and `a01282f4 00f19f97` LDRLS pc,[pc,r0,lsl #2] accept both indices. At index 5, DATA `a0128310` begins `549912a0` -> a0129954. At index 0x49, DATA `a0128420` begins `a89012a0` -> **a01290a8**. `a01290a8 45af0aea` B -> a03d4dc4. They are distinct direct table targets; no later path is excluded. On this marked build the table entry is a tail branch, not an ordinary BL.

## One selected ordinary path to the established indirect field

Let G=0xa03d4fc0, a RAM/state area used by this marked build; its structure extent and purpose are not assumed. At a03d4dc4..e80, `G+0x24` must be zero; if `G+8` is zero, a03d4de0 goes straight to a03d4e74. If nonzero, further snapshot/handle comparisons and object-byte/count checks can instead reach the same point; failure reaches a03d4e7c. The simple selected zero case avoids claiming any unobserved values. `a03d4e74` forms low 0x334c and B -> a01290ac, which completes the address a0fb334c; at a01290b0/b8 the byte must be zero to take the non-retry continuation. Calls a021f798 and a021f7c0 and all intervening calls are assumed to return normally with required state preserved.

At a03d2f28/30, `[G+0x28] != 5` selects a03d2f64 `ab2cf9eb` BL a021e218. If that call returns zero and `[G+8]` is still zero, a01290f8 -> a03d4eb8 -> a03d4edc calls a064e48c; assuming it returns zero, a03d4d38..50 calls a021d998. If this also returns zero, a0129100 -> a03d2cd0, whose a03d2ce8 `2c2df9eb` calls a021e1a0. These are sufficient conditions for one path, not a complete state machine or a proof that any opaque call succeeds. Other branches are not reduced to these assumptions.

`a021e1d0` subsequently calls a045c200 on the handle loaded from [a13c8224]. The existing field-provenance export establishes, for the selected successful creation with its value unchanged, `a045beec` writes config callback a021cc7c into composite O+0x84 and `a045c288/2b4` reads/calls it after the relevant object/mode/element guards, with event 0x0200000f and byte 1. This is the actual indirect field on the selected 0x49-to-start path; it is not the separately registered RPC14 service field `[a1a30f08]` whose selected callback value is a0243d48. The two owning addresses and target values differ, excluding their direct identity for these selected registrations. Calls to opaque functions, runtime memory validity, same-handle selection and preservation are explicit conditions.

## Criterion and remaining edge

RTOS-02 requires writers/readers/targets and conditions, or a bounded counterexample for each claimed edge of the selected 0x49 -> encoder -> RPC14 chain. This export connects one sufficient conditional command-49 route to the already established composite +0x84 writer/reader and excludes identifying its direct target with the distinct RPC14 callback. Author verdict remains PARTIAL: a positive or negative edge from the ensuing callback/event and asynchronous application state to actual RPC14 invocation has not been established. Distinct direct targets/command indices do not exclude an indirect asynchronous connection. Runtime registration, DSP start, event delivery and RPC invocation are not observed.

## Сохранённые артефакты

Исходный отчёт, exports, скрипты и журналы:
`F:\TEMP\opencode\yi-preserved-20261219\rtos02-command49-selected-field-20261219\`.
При переносе новых проверок, пересчёта хешей и ревью не проводилось.
