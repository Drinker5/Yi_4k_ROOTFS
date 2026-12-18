# Container marking gate — local-busy v2 — 2026-12-19

## Decision: blocked before packaging

No installable/flashable container was created. The required distinguishable
runtime marking has **no established safe mechanism** in the evidence reviewed.
Per instruction, this gate does not change arbitrary version strings or
updater metadata merely to make the file look different.

The owner requires a marker that distinguishes this experimental build from
stock 1.10.52 and other candidates on the camera display and/or successful
update screen, while retaining update compatibility
([`docs/webcam-next.md`, “Требование к следующей сборке”](../../../docs/webcam-next.md#требование-к-следующей-сборке)).

### What is established, and what is not

- The exact parent image is
  `F:\TEMP\opencode\YI-4K-Z16V13L-1.10.52-webcam-429728b6.experimental.bin`,
  59,188,220 bytes, SHA-256
  `429728b662e8ef4b4c3b00fdd1e41bd705d28a5991ea394c827cab75e723b37b`.
- Its RTOS payload is at container offset `423424` (entry header offset
  `423168`), length `7,491,432`, and is the prior exact experimental RTOS
  `523634af1198d5929cd7e5542fde6e5e95c16016d26789c72fd21ff56acae4c7`.
- The requested replacement is the independently verified local-busy raw
  candidate at
  `Z:\opencode\yi-rtos-523634af-localbusy-v2-candidate.a9s`, length
  `7,491,432`, SHA-256
  `6b6bffb49acb49c5c2f34b4f3fe978b94eca5525afa414866fd3c401b7fd76cd`.
- The RTOS entry header currently contains raw `version=0x01000000`
  (decoded by the extractor as `256.0`) and `build_date=0x07e20616`
  (`2018-06-22`). The associated extracted `.a9h` records the same values.
  Evidence in [`docs/experiments/086-ghidra-installed-lrtos.md`](../../../docs/experiments/086-ghidra-installed-lrtos.md)
  uses these as section/header metadata and load-address provenance. It does
  **not** show that either field is rendered on the camera or success screen.
- `amba_fwpak_yi.py` exposes parsing and packing of those entry-header fields.
  The prior pack experiment proves it can repackage an unchanged set of
  sections and recompute entry/cumulative/main/final CRCs; it does not prove
  how the updater or UI interprets a changed version/date.
- `docs/build.md` says independent signature verification was not performed.
  No signature requirement, signing key/process, or verification procedure
  for modified images was established here. CRC recomputation is not a
  signature.
- No documentation or source evidence was located that maps a safe,
  user-visible marker to a supported field while proving compatibility with
  update acceptance. Therefore neither the RTOS entry version/date nor an
  arbitrary string in updater/other payload is a justified marking point.

### Concrete blocker and choices

**Blocker:** “change displayed version/build identifier” is a requirement, not
a defined implementation. The available evidence does not establish a field
whose modification both appears on the requested display and remains accepted
by the updater. Packaging the image without such a verified marker would fail
the owner's explicit requirement; changing guessed metadata would risk an
unverified compatibility regression.

Next steps require one of:

1. Owner selects/authorizes a specific *proven* UI-visible marking surface
   (with evidence for display and updater behavior), then this offline build
   can use it and validate it; or
2. Owner authorizes a bounded offline investigation of updater acceptance and
   version-display paths to identify and test a compatible marker; or
3. Owner explicitly revises the requirement to accept an artifact-only
   filename/manifest distinction. That would not satisfy the existing
   on-camera/success-screen requirement and must not be represented as doing so.

No choice is assumed. The first two keep the requested on-device distinction;
the third changes the criterion. No candidate container can be reported as
ready pending this decision/evidence.

## Read-only audit artifact

`container-marking-gate-20261219.py` verifies the complete parent and raw
candidate hashes, sizes, RTOS entry offsets, and current RTOS entry metadata.
It prints a JSON blocker manifest and never writes an image or edits inputs.
Reproduction:

```powershell
py -3 -B experiments/usb-mode/results/container-marking-gate-20261219.py
```

The full base section inventory and SHA-256 values are in
`container-marking-gate-20261219.json`. No container CRCs were recomputed
because packaging was correctly blocked; there is no signature or readiness
claim. All other payloads, the base image, project build sources, device and
camera remain untouched.
