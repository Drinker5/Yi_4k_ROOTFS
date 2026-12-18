# UVC base FIFO → publisher queue consumer replay

## Harness audit correction (2026-12-17)

The previous `type 8` and unregistered empty-queue observations are invalid:
the `manager.Uc` monkeypatch leaked across scenarios, so later runs reused
the first `queue_events` closure. The queue receive stub also ignored queue
identity and removed from a shared FIFO, and consumer progress was gated on
registration. Those outputs are not reliable evidence; camera diagnosis is
not established. The six earlier pure-Python tests were helper-level/local
simulations; they did not exercise `run_case` hooks or `main` and did not
establish integration behavior. A later audit found a P1 queue-identity
mistake: send targets scheduler queue `0xA19662BC`, distinct from payload FIFO
`0xA142FA30`. Source now names them separately and checks/drains scheduler
messages independently from the 20-byte payload FIFO. AST/fake-CPU tests
extract actual source definitions without importing Unicorn or loading or
executing firmware. They establish Python harness behavior only, not firmware
or camera behavior.

Offline-only Unicorn investigation for RTOS image SHA-256
`523634af1198d5929cd7e5542fde6e5e95c16016d26789c72fd21ff56acae4c7`.
No camera, host device, real volume, or network transport is used.

## Current test and boundaries

`check_uvc_fifo_link.py` reuses `check_rec_fifo.replay(..., pool="boot")`.
That runs the real REC setup/registration and real FIFO initializer. The test
injects one bounded 32-byte descriptor at `A0452254`'s API boundary. It models
single-thread ThreadX mutex acquire/release success and a successful bounded
queue send; it does not hook UVC callback or FIFO dispatch. The queue-send
boundary records queue, source address, wait argument, and 32 bytes from the
real message source. Consumer scheduling/receive remains to be implemented.

An earlier harness mistake was using the channel as publisher argument and
testing `A142FB60+0x10` instead of dereferencing the global virtual-FIFO
pointer. Corrected ABI checks now use `producer=rd(A19CA388)` and
`rd(rd(A142FB60)+0x10)`. Current replay checks producer base/parent/channel
fields; the virtual parent link is measured without synthetic repair.

## Queue xref survey

Little-endian image references to `A19662BC` are at:

* `A0452028`
* `A0452B64`
* `A0452E98`

These are candidates for queue initialization and its producer/consumer
references. They are not yet sufficient to claim which task receives the
message; next step is A32 disassembly around these references and tracing the
queue-create arguments into the corresponding receive loop.

The current replay exposes the layout concretely:

```text
virtual FIFO = rd(A142FB60) = A3000D90
virtual+0x10 = A3000000 (producer base)
virtual+0x08 = A19C9EC0 (channel)
virtual+0xA4 = A0233434 (registered callback)
```

Thus the callback slot belongs to the virtual FIFO object at `+0xA4`; the
unregistered control clears this field. Do not infer this from the channel
object or from the separate A045E7DC publisher.

Image A32 references to queue `A19662BC` are found at `A0452028`,
`A0452B64`, `A0452E98`. Disassembly identifies `A0452B68` as a candidate
queue-consumer task body: it calls `TX_QUEUE_RECEIVE` at `A0452CA8` using
`r5=[r4+0x10]` as a gate and queue `A19662BC` at `A0452CB4`. Invoking it with
the producer base as its task argument returned without receiving; that
argument does not establish the real task context, so no dispatch result is
claimed from that attempt.

## Captured publication queue messages

The TX_QUEUE_SEND boundary is at `A03BC598`, queue `A19662BC`, source
`A1FEFFB0`, wait `0`. With type 1/registered, two 32-byte messages were
captured:

```text
00000010000000a3000000000000000000000000000000000000000000000000
02000004000000a3000000000000000000000000000000000100000001000000
```

Type 1/unregistered, type 8/registered, and type 8/unregistered captured no
queue sends. This only records the real producer's queue-send request; the
scheduler stub's successful return is not queue consumption or delivery.

## Significant runs

### Baseline runner before ABI correction

Earlier run reached a mutex assertion at `A03BC46C`, not a camera result.
Corrected in the new test by a narrowly scoped, explicitly modeled
single-thread mutex success at address `A19C62FC`.

### After ABI correction, before queue capture

Four scenarios reached `A0452254` return `R0=0`, with no callback/sender.
This is not evidence of delivery. Previous output was kept as
`check_uvc_fifo_link.last-run.txt`.

### Latest

The current script captures TX queue-send arguments and message bytes, then
attempts the `A0452B68` consumer routine. It does not receive because the
correct worker/task argument and initialized gate remain unresolved. The
unique command/output and artifact SHA-256 are recorded in the corresponding
`results/uvc-fifo-link-20261217-*.txt`; no consumer dispatch result is claimed.

Run `uvc-fifo-link-20261217-05.txt` additionally records a consumer attempt:
after the two sends, the candidate `A0452B68` returned at `A2000000` without
calling the modeled `A03BC4AC` receive hook. The two queue messages remained
pending; no callback/sender PC was reached. This is a wrong/incomplete task
context attempt, not a firmware rejection. It leaves the receive-loop gate
(`r5=[r4+0x10]`) and actual worker argument to recover from initializer/task
creation evidence.

Current script SHA-256:
`65770589c7421262e128590c96c73a748d634bb18f66ccd9bf5802133e4e2a72`.
Current run output file:
`results/uvc-fifo-link-20261217-05.txt` (its header records its script/image
hashes, exact command, and stub boundaries).

### Consumer receive progression (runs 06–12)

The virtual FIFO object is the evidence-backed task context candidate:
`A3000D90+4 == A3000D90`, `A3000D90+0x10 == A3000000`. Passing
`A3000D90` to `A0452B68` reaches its actual `A03BC4AC` queue receive at
`A0452CE4`; passing producer base did not. Disassembly of `A0452B68` shows
the preceding `A03BC4F0` call is the semaphore gate (not the receive), and
the receive call is `A03BC4AC`. The test models semaphore availability and
feeds only the previously captured queue messages.

The worker receives the exact 16-byte queue entries (queue create/receive
uses four words). It consumes the initialization notification and the
`0x04000002` publication message, but has not reached `A0233434` or
`A04C9488`. Its task iteration also posts `0x04000004` messages; the test
limits worker execution to four iterations to keep scheduler progress bounded.
This is not yet a delivered callback result.

Run 12 output is
`results/uvc-fifo-link-20261217-12.txt`; test SHA-256
`25b9c87643d87608a26b2c7d177aea5a81acf53a6945bba39dc70cc649ee9a09`,
output SHA-256
`abe52a8ffd45d636c7039d1ebc425bddf6963842fdadd3681486cf28a7fc7aa2`.
## Python deque normalization and fake-driver scope (2026-12-17)

Deque records now use one explicit mapping shape (`queue`, `dst`, `bytes`)
for payload-FIFO and scheduler receives, and report formatting reads those
fields. `uvc_fake_driver.py` provides reusable AST function compilation and fake
CPU/replay components. Existing AST tests only execute the captured send-hook
wrapper; they do not execute complete `run_case`/`main` end-to-end. Therefore
they do not independently establish payload receive reports, successful
scheduler drain, pending/budget failure paths, or replay-exception cleanup.
No binary/ARM/firmware, Unicorn, camera, or network was exercised.

