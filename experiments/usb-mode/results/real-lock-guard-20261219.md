# Real PipeDelete lock refusal and sticky guard (offline)

## Result

On the exact RTOS input `F:\TEMP\opencode\yi-rtos-523634af.experimental.a9s`
(SHA-256 `523634af1198d5929cd7e5542fde6e5e95c16016d26789c72fd21ff56acae4c7`),
the test executed the real wrapper at runtime `0xA021E658` and its raw
`0x2D4BF4` LDREX lock path. The wrapper was not stubbed.

One Unicorn machine was initialized once, then used for both deliveries:

1. Startup left raw image guard bytes zero at `0xA03D4FE4`. Test fixture set
   lock `0xA03D4FF4=1`. Event `E2001005` reached wrapper `0xA021E658`.
   ARM executed LDREX/CMP/BNE, CLREX, `MVN r0,#0`, `BX lr`; return was
   `0xffffffff`. Caller ARM at raw/runtime `0x2D4D44` wrote
   `0xffffffff` to guard. Exactly one guard write was observed.
2. External-owner-completion fixture changed only lock to zero. Guard was
   explicitly not changed. The repeated event returned `0xffffffff`, guard
   remained `0xffffffff`, and wrapper call count remained one: stale guard
   prevented another delete-wrapper call.

This demonstrates the modeled real transient busy refusal -> sticky guard
path and retry suppression. It does **not** establish that lock contention
occurs on a camera, nor that any observed camera event took this path.

## Exact evidence and boundaries

Raw/runtime bytes were checked equal before execution:

| Raw offset | Bytes | ARM instruction |
|---|---|---|
| `0x2D4BF4` | `9f2f9ce1` | `LDREX r2,[ip]` |
| `0x2D4BF8` | `000052e3` | `CMP r2,#0` |
| `0x2D4BFC` | `0c00001a` | `BNE 0x2D4C34` |
| `0x2D4C34` | `1ff07ff5` | `CLREX` |
| `0x2D4C38` | `0000e0e3` | `MVN r0,#0` |
| `0x2D4C3C` | `1eff2fe1` | `BX lr` |

Unicorn `2.1.4` executed the actual LDREX and CLREX busy path (PC trace
contains runtime `0xA03D4BF4` through `0xA03D4C3C`); no STREX success path was
needed for this busy-lock test. The complete successful delete path was not
run or claimed. Instruction count is capped at 10,000 for each run. Assertions
require exact input hash, mapped bytes, busy return, guard writer PC/value,
no guard change on retry, and no retry wrapper call.

Only startup/platform inputs and lock state are synthetic. Explicit
platform/logging services remain stubbed at raw offsets
`0x1A70EC`, `0x2BC320`, `0xE6598`, `0x11F798`, `0x11F7C0`, `0x11E218`,
`0x11D998`, and `0x11E1A0`; wrapper `0x11E658` is deliberately absent from
that list and executes ARM. Initial lock zero comes from raw image startup;
the busy value and later owner-completion lock clear are external fixtures.
Guard is never set/cleared from Python; its only nonzero write is observed
from ARM. No camera, device network, host driver, or physical volume used.

Reproduce:

```powershell
Z:\opencode\yi-fifo-check-venv\Scripts\python.exe -B experiments/usb-mode/results/real-lock-guard-20261219.py
```

Script SHA-256:
`332c84312593fc0704da2e44d467a813e97926c3c2e9ae83e221023259cf465e`.
Trace SHA-256:
`8f103d2013f75f063515062e3a51f63e4842631d2d853fab4c68150a44a07793`.
