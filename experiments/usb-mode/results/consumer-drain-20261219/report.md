# Consumer drain model boundary — 2026-12-19

## Result

Pinned RTOS input `yi-rtos-523634af.experimental.a9s`:
`523634af1198d5929cd7e5542fde6e5e95c16016d26789c72fd21ff56acae4c7`.
Fresh single scenario: H.264-like descriptor type 1, successful REC registration,
same boot-pool fixture, no poisoned-slot/retry branch.

The sender was **not reached**. The first consumer receive transition is
unsupported by the current scheduler model, before any event dispatch:

* The firmware's three captured queue-send calls target `0xA19662BC`.
  Their exact 16-byte messages begin with words `0x10000000`, `0x04000002`,
  `0x04000004` respectively (the third full message is
  `04000004900d00a30000000000000000`).
* Executing ARM consumer `A0452B68` reaches the queue-receive service
  `A03BC4AC` with queue handle `0xA3000E5C`, wait `1`, destination
  `0xA1FDFFAC`.
* The isolated scheduler has no messages under `0xA3000E5C`; its only pending
  queue is `0xA19662BC`. The harness therefore takes the modeled no-message
  return (`R0=0xffffffff`, PC=LR) and firmware returns to the consumer tail.
  Re-entering consumer ARM code repeats the same receive with no dispatch.
* No dispatch callback was entered; sender call count stayed zero.

This is the exact unsupported transition: the current replay does not establish
whether the two queue handles are aliases, nor how the target RTOS queue
object maps the producer's `A19662BC` send to the worker's `A3000E5C` receive.
Routing messages across those handles would force success without a verified
ThreadX contract, so it was deliberately not done. This localizes a harness
queue-object/scheduling boundary, not a firmware branch failure and not an
apparatus cause. The old `/25` is not counted as evidence.

## Reproduction

```powershell
Z:\opencode\yi-fifo-check-venv\Scripts\python.exe -B experiments/usb-mode/results/consumer-drain-20261219/check_uvc_fifo_link.py F:\TEMP\opencode\yi-rtos-523634af.experimental.a9s
```

Python 3.12; Unicorn 2.1.4 in the existing isolated venv. Assertions on;
per-consumer ARM budget 100,000 instructions; bounded to producer/worker
consumer entries (at most four). The initial REC replay uses its existing
20,000 instruction limit. Repeated worker entries did not change the result.
Observed send message types: `0x10000000`, `0x04000002`, `0x04000004`.
Observed callback dispatches: 0. Sender calls: 0.

Actual ARM executed: registration, publish, and `A0452B68` consumer through
the first `A03BC4AC` service boundary and its firmware return path.
Modeled assumptions: local bounded TX_QUEUE_SEND capture/accept on
`0xA19662BC`; synthetic single-thread mutex/semaphore results; local
TX_QUEUE_RECEIVE only serves messages matching its exact requested queue ID.
No callback/sender success is injected. No codec/DSP/USB controller or camera
is involved.

## Artifacts and hashes

`check_uvc_fifo_link.py` (isolated replay with bounded repeated worker entries):
SHA-256 `94021eaff2e74f58cf19c61de78e591b48f9c257767321c05159851fd4a23e14`.
`trace.txt`: raw stdout/stderr, SHA-256
`b5d28217566ea71fb176caeea7c967eb728a67afa14b335ee029a2a6ef2efbf0`.
Copied dependencies `check_rec_fifo.py`, `check_manager.py`, and `uvc_queue.py`
are in this unique directory so the command does not edit or depend on dirty
test files. Their SHA-256 values respectively:
`8651a22b43acc017cadde8f751177200abfd69721d31cff3d2217a202f7dcd7b`,
`078608d90dab45f740b8942408016234a49c8f89a684506dfea0d27d4a286b91`,
`21417bce47ddf6116114bb6c8cff7e147d8ad96979aad1e8a5616f81e639988f`.
Report SHA-256 `509e2b6aa745674317fa9bbc62ff3b433a12c8d8662b161e43b03a998b5f86fa`.
The RTOS hash is stated above.
