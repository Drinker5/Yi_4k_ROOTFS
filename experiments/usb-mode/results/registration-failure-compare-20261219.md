# FIFO registration failure comparison — offline, 2026-12-19

## Result and boundary

Pinned input `F:\TEMP\opencode\yi-rtos-523634af.experimental.a9s`:
SHA-256 `523634af1198d5929cd7e5542fde6e5e95c16016d26789c72fd21ff56acae4c7`.
Only ARM/Thumb firmware execution is Unicorn; no camera, device network, host
drivers, or physical volumes used.

The paired replay selected the same REC path and selectors `[5, 6, 0x12]`.
Success: registration return `0`, `FB50=1`, `FB60=0xa3000d90`,
slot active, allocation `262144` bytes. Failure: the modeled allocation
boundary returned `UINT32_MAX`; registration return was `0xffffffff`,
`FB50` nevertheless remained `1`, `FB60=0`, slot remained active and
allocation-size state remained `262144`. A direct retry found the slot
occupied and did not allocate; `FB60` remained zero.

This distinguishes the narrow question: the failed allocation/registration
does **not** prevent the modeled selector flow from returning with transmit
enable `FB50` set. It leaves inconsistent/partial registration state. It does
not prove hardware cause.

**Sender reachability remains unmeasured in this comparison.** The current
`check_uvc_fifo_link.py` path fails before sender: its producer/worker
scheduler handoff retains three pending events while the consumer consumes
one, exhausting its queue budget. This test ends at the manager replay and
retry. Thus it cannot establish whether a sender call occurs despite the
failed registration; do not infer that from `FB50`.

## Procedure

Environment: Python 3.12; isolated `Z:\opencode\yi-fifo-check-venv`;
Unicorn `2.1.4`; Capstone `5.0.6` used to inspect the ARM routine.
No project requirements were installed/changed. No `requirements*.txt` or
`pyproject.toml` was found for `experiments/usb-mode`.

Command:

```powershell
Z:\opencode\yi-fifo-check-venv\Scripts\python.exe -B Z:\opencode\yi-fifo-run\registration_compare.py F:\TEMP\opencode\yi-rtos-523634af.experimental.a9s
```

The replay uses existing instruction limits: 20,000 instructions for the
manager delivery and 5,000 for retry. The successful registration path and
the allocation-failure path each ran once; both assertions passed.
Failure is injected at the allocation API boundary (`A029A7D8`, return
address `A0450C4C`) rather than by clearing a callback flag after success.
The ARM routine at raw offset `0x3509dc` uses `R0=0` for success and
`R0=0xffffffff` for failure (including the no-free-slot return at
`0x350d24–0x350dcc`); this supports interpreting the captured result.

## Artifacts

Out-of-tree replay script:
`Z:\opencode\yi-fifo-run\registration_compare.py`, SHA-256
`19f2aea45c2311b9cda631a336c048d7a044ca9b0b15903907eb70bb3403e151`.
Trace: `Z:\opencode\yi-fifo-run\registration-compare-trace.txt`, SHA-256
`30cfb5536d74bd68d2ce0d76fa14e87fe27f08b1901a981dfd27c83b48b10ddd`.
Harness copy `check_rec_fifo.py`: SHA-256
`8651a22b43acc017cadde8f751177200abfd69721d31cff3d2217a202f7dcd7b`.
Manager copy `check_manager.py`: SHA-256
`078608d90dab45f740b8942408016234a49c8f89a684506dfea0d27d4a286b91`.

Emulated firmware: selector, REC manager, registration/allocation routines
and their ARM branches. Assumptions/stubs: ready poll, synthetic byte-pool
setup, ThreadX lock/queue calls, and allocator failure return at its API
boundary. No sender, codec, DSP, USB controller, or hardware scheduling
behavior is modeled. No product files were edited; the report is the only
new project-tree file.

## Paired-pool confound closure

Follow-up used one identical boot-pool fixture for both arms, with matching
USB selector (`0x20`), selector path, selector sequence `[5, 6, 0x12]`,
pool initialization and allocator request sizes `[327744, 262208]`. Only the
allocator return differed: normal allocation in the control, versus `-1`
(`0xffffffff`) returned at `A029A7D8` for the first 262144-byte request in
the failure arm. This is the caller's accepted failure contract: at
`A0450C4C`, firmware executes `CMP r3,#0; BNE failure`, and the failure path
ultimately returns the nonzero allocator result. The specific hardware
allocator/status code remains unknown; `-1` is an allowed nonzero modeled
status, not a claim about a device's exact error code.

Paired outcome:

| Arm / observation point | registration rc | FB50 | FB60 | active slots |
|---|---:|---:|---:|---:|
| control, initial registration | 0 | 1 | `0xa3000d90` | 1 |
| failure, initial registration | `0xffffffff` | 1 | 0 | 1 (poisoned) |
| failure, retry through same multi-slot pool | 0 | 1 | `0xa3000e88` | 2 |

Thus initial failed registration leaves `FB50=1`, `FB60=0` with the first
slot active, but **retry is not blocked** in this shared 22-slot fixture:
the occupied poisoned slot is skipped and a second free slot is registered.
The prior single-slot/fixture retry result does not generalize to this
same-pool condition. This closes the initial-state confound and refines the
retry conclusion. No sender/camera inference is made.

Reproduction command:

```powershell
Z:\opencode\yi-fifo-check-venv\Scripts\python.exe -B experiments/usb-mode/results/replay-paired-pool-20261219.py F:\TEMP\opencode\yi-rtos-523634af.experimental.a9s
```

Paired script SHA-256:
`413453b4ee95b29a41b6c8c61a399e251171cb88c671a63d7914e81cf845d7b6`.
Copied harness `paired_harness.py`: `9d179dafc74dd2300b6388f045e35188b5afd8778e30616fa17cc84487533cb0`.
Copied manager `check_manager.py`:
`078608d90dab45f740b8942408016234a49c8f89a684506dfea0d27d4a286b91`.
Paired trace: `replay-paired-pool-20261219.trace.txt`, SHA-256
`f21602f23ef2d9c8b213e7a2536317b1daf908c1c15be0c85566ee01e630428c`.
