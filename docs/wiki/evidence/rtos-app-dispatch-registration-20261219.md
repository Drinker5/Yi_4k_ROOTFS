# RTOS-02: application table init → selected +0x28 callback

## Scope and evidence

Headless `-readOnly -noanalysis` exports `registration-export.txt` and `init-export.txt` in the isolated DcfIsolated RTOS project; scripts and logs retained. Program metadata: marked SHA-256 `38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`, ARM LE, block `a0100000..a0824f67`, imageBase 0 metadata, offset VA-a0100000. `GHIDRA_EXIT=0`, `INIT_GHIDRA_EXIT=0`; requested functions decompile successfully. No independent hash/test, target execution, hardware, device network, shared GUI, Git, wiki or protection research. Init window uses bounded pseudo-disassembly; names and structure extents are tentative.

## Table initialization and registration

At `a019d630/63c`, r0 is formed as `a1056250`, and `a019d634` sets r1=0x1e; `a019d644 abaaffeb` calls `a01880f8`. That function writes its r0 to `[a104e5a0]` at `a0188128`, r1 to `[a104e598]` at `a0188130`, and zero to `[a104e5a4]` (count) and `[a104e594]` (current index) at `a0188134/38`. Thus on this successful init path table A is the constant runtime address a1056250 and I initially zero; neither table's runtime contents nor memory lifetime are established by raw bytes.

`a019d64c/654` form r0=`a069b03c` and `a019d664 b6aaffeb` calls registrar `a0188144`. Its `a0188158..60` loads count and capacity, and on signed count<capacity `a0188174` stores count to [entry+0], `a018817c` increments the count and `a0188180` stores the entry pointer into A[count]. Starting from count=0 and capacity=30, normal return and no intervening modifications, A[0]=a069b03c, count=1. The next local registration `a019d698/69c/6a0` passes a069b3b0; if intervening calls return without modifying registration state, it creates A[1]=a069b3b0. This is an observed selected sequence, not a complete list of all app entries.

## Getter and selected callback

`a01881f4..8210` reads I=[a104e594], A=[a104e5a0], then writes A[I] to the caller's result pointer. On the just-initialized I=0 path after first successful registration, provided neither index/table nor entry callback changes before use, the previous event dispatcher uses A[0]=a069b03c. Its +0x28 word is raw Ghidra DATA at a069b064: bytes `d00210a0` -> **a01002d0**, even A32 address. DATA `a069b03c` (64 bytes) is preserved in init-export.txt. Therefore the concrete conditional indirect call `a019f8dc` target is a01002d0 for this initial-I=0 entry; the target's body and event response were not investigated. No string-backed application name has been established.

For the separately registered entry a069b3b0, raw DATA +0x28 at a069b3d8 is `083811a0` -> **a0113808**. If I=1 and this table/entry is retained unchanged, the same dispatch selects that different target. Registration of entry 1 does not itself write I=1, and its raw presence is not runtime selection. These two alternatives are not an exhaustive set of all applications.

## Index-changing boundary

Besides initialization, `a0187f80` uses input index after bounds checks and compares a candidate field +4 with the current entry's +4; `a0187fe0` writes the input index to `[a104e594]` only on the equality branch. `a0187e94` also writes a loaded entry field to that same index at `a0187f04` under its own selection conditions. Thus I can change after initialization; no claim that I remains zero or that I=1 is reached. Runtime selection, entry mutations and concurrent state are unobserved, and paths outside these exported writers are not excluded.

## Result

This closes one bounded provenance chain: `a019d644 -> a01880f8 -> A/I init`, `a019d664 -> a0188144 -> A[0]`, and conditional getter/dispatch -> `a01002d0`. It also identifies the distinct raw target a0113808 for the separately registered entry 1, without claiming that entry is selected. Event delivery and target behavior remain unknown; no chain to RPC14 or absence of an asynchronous chain is asserted. RTOS-02 overall remains PARTIAL; this field result is not the whole criterion.

## Сохранённые артефакты

Исходный отчёт, exports, скрипты и журналы:
`F:\TEMP\opencode\yi-preserved-20261219\rtos02-app-dispatch-registration-20261219\`.
При переносе новых проверок, пересчёта хешей и ревью не проводилось.
