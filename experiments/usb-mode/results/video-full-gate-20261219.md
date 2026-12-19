# Useful video diagnostic module: offline gate FAIL

The one-gate decision is **FAIL**. No linked module for the required combined
contract was built or executed; the existing 2750d is attempt-only and is not
reclassified. No camera, device, card, package, commit or SDK download.

Audit source `experiments/usb-mode/audit_video_full_gate.py` SHA-256:
`aecbd6a5e24f6465a81121e966662df4c759d764d5f593c1639b1cc2daef1764`.
The generated machine-readable report is
`Z:\opencode\yi-video-full-gate-final-20261219.json`, SHA-256
`da60c0a8ca14688a3784b19d5acd4a01e8d8eaecb31459d45dc00aca55072273`.
Z: is temporary; the command reproduces it with a new output path.

```
$env:PYTHONPATH='Z:\opencode\yi-diag-deps'
py -3 -B experiments/usb-mode/audit_video_full_gate.py `
  'F:\TEMP\opencode\yi-stock-fw-extract-e76327547efd4a2db71210b8a6bc2ed5\out\parts\_part_lrtos.a9s' `
  'F:\TEMP\opencode\yi-preserved-20261219\yi-localbusy-v2-2749r-marked.a9s' `
  --report 'Z:\opencode\yi-video-full-gate-repro.json'
```

Actual result, exit 2:

```
FAIL useful diagnostic module: required hook/descriptor contracts unverified
baseline=523634af1198d5929cd7e5542fde6e5e95c16016d26789c72fd21ff56acae4c7 exact=38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9
owned code=264 state=256 other tails=[4, 4, 8, 8, 0]; overlap=none
linked useful module size=NOT BUILT; executable coverage PASS=NOT CLAIMED
```

The source linker reproduced its pinned 52-hook baseline and its recorded
writes are disjoint from the busy adaptor and both diagnostic reservations;
the exact marked raw has zero bytes in the diagnostic reservations. The
separate `test_diag_writable_window.py` evidence models writable mapping and
backup/restore for the state, not hardware or safety of new hooks.

Concrete missing contracts:

* `A02333AC` posts `E2001005` via `A01E6598`; the supplied evidence does not
  establish a correlated **start-operation return and handle** or safe hook ABI.
  FIFO creation does have the separately reported `A02335C4` return/handle
  candidate, but it does not fill the start gap.
* `A04C9488` is an entry observation in the older 523634af harness; exact
  2749r submit callsite, post-return status meaning and displaced-instruction
  ABI for an instrumentation hook are not established in 091.
* 091 reports peek descriptor `+0x18` as length; the older harness models
  its synthetic publication descriptor `+0x18` as pointer and `+0x1c` as
  length. These may be different structures; their relationship and exact
  metadata-only fields must be established, not assumed.

The existing linked 228-byte block is a lower reference for attempt-only
coverage, **not an estimate of the full module**. No defensible size bound
for the requested linked implementation is available until the missing hook
and data contracts are resolved. STOP: no alternate reduced build or further
research cycle is performed in this gate.
