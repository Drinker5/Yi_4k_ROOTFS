# Busy provenance prototype verification (offline)

## Result

Exact RTOS `yi-rtos-523634af.experimental.a9s` SHA-256:
`523634af1198d5929cd7e5542fde6e5e95c16016d26789c72fd21ff56acae4c7`.
Python 3.12, Unicorn 2.1.4, assertions enabled, each ARM run capped at
10,000 instructions. Five cases each ran a first event and a retry. The
candidate modifications exist only in the emulated RAM; the input image was
not changed.

| Case | First return / guard | First-call create | Retry / final guard | Retry create |
|---|---|---|---|---|
| busy lock (`LOCK=1` before LDREX) | `-1`, guard 0 | 0 | return 0, guard 0 after external modeled owner completion (`LOCK=0`) | 1 |
| pre-lock guard (guard initialized to `-1`) | `-1`, guard `-1` | 0 | `-1`, guard `-1` | 0 |
| STREX-fail (injected result 1) | `-1`, guard 0 | 0 | return 0, guard 0 | 1 |
| late delete helper refusal | `-1`, guard `-1` | 0 | `-1`, guard `-1` | 0 |
| success control | 0, guard 0 | 1 | return 0, guard 0 | 1 |

Both transient refusal paths (initial nonzero lock and STREX result 1) bypass
create in that same invocation. After lock is free, retry may proceed. The
pre-existing guard and late failure remain fail-closed and suppress retry.
Guard writes observed: none in transient/pre-guard/success cases; one ARM
write at `0xA03D4D44` in the late-failure case.

The success row is a path/control only: the existing prototype counts entry
to the create API stub, which returns success. It does not execute or prove
the complete create/delete implementation. Likewise, late failure is injected
at the helper service boundary described below.

## STREX limitation and injection boundary

A separate Unicorn probe executed real `LDREX; CMP; MVN; STREX; CMP; BX`.
A same-engine `mem_write` immediately before STREX left the monitor valid:
STREX returned 0 and wrote `0xffffffff`. This does not model another CPU or
an IRQ. Therefore STREX failure in the main case is explicitly injected at
the first instruction after real STREX, raw offset `0x2D4C08` (runtime
`0xA03D4C08`), immediately before the real `CMP r3,#0`. The observed real
STREX result was 0; the harness forces result register R3 to 1 and restores
lock memory to 0 to represent failed-store semantics. It then executes the
real BNE, CLREX, and patched busy-return trampoline in ARM. This is a tested
post-STREX path, not reproduction of physical interference.

The emulated code checks exact candidate-patch preimages at raw
`0x2D4C38`, `0x2D4C30`, and `0x2D4D40`; the temporary cave and patch targets
are Unicorn RAM only. Raw image bytes were loaded at runtime base `0xA0100000`.
Unrelated platform/logging calls are stubbed at raw offsets
`0x1A70EC`, `0x2BC320`, `0xE6598`, `0x11F798`, `0x11F7C0`, `0x11E218`,
`0x11D998`, and `0x11E1A0`. `0x11D998` is counted as the create boundary,
not executed. The wrapper at `0x11E658`, lock code, caller, guard store,
retry path, and CLREX branch execute as ARM. Late failure is injected at
raw `0x35C19C`, returning `-1` to exercise the acquired-lock fatal path.

## Reproduction and artifacts

```powershell
Z:\opencode\yi-fifo-check-venv\Scripts\python.exe -B experiments/usb-mode/results/busy-provenance-verify-20261219.py
```

Script SHA-256:
`4dbb257c14c273d264d106c8ac9fdfa7b7c86c3df65cda3b4fa31cf0161848d3`.
Trace SHA-256:
`f013ab9ab991604298de68af734b5e2992cbe5b05f8b3b62c7fface33d375e48`.
No camera, device network,
host driver, or physical volume was used. No shared dirty file was edited.
The result characterizes this emulator prototype only, not real IRQ
frequency, concurrency, or camera behavior.
