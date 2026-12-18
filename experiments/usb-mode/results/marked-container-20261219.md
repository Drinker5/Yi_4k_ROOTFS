# Marked local-busy v2 container — offline build record

## Result

Owner approval is recorded: **“да меняй цифру и всё”** authorizes a
same-length one-digit change to the visible version; no further digit choice
approval was requested. The chosen label is `2748r` → `2749r`.

The exact consumer was verified in the experimental RTOS:

- Raw byte offset `0x441ACC` / runtime VA `A0541ACC`: `   Build  %s\0`.
- Raw byte offset `0x441ADC` / runtime VA `A0541ADC`: `2748r\0`
  (`32 37 34 38 72 00`).
- Ghidra was confirmed on `yi-rtos-523634af.experimental.a9s`, ARM:LE:32:v7,
  exact SHA-256 `523634af1198d5929cd7e5542fde6e5e95c16016d26789c72fd21ff56acae4c7`.
  The function at raw `0x2D43C` / runtime `A012D43C` formats the Build row by
  calling `FUN_003F9450(..., A0541ACC, A0541ADC)` and passes the resulting
  string to `FUN_00101F58(0, 0x1D, ...)`; that function dispatches it to the
  display objects via `FUN_00100CB4`. Its caller `FUN_00035660` invokes this
  among other UI rows. This establishes a GUI text-rendering consumer for
  the Build marker, not merely a log-string reference.
- A separate `1.10.52\0` remains unchanged at raw `0x439FF4`; context identifies
  it with the `REC_CONNECTED_CAM` log format. The complete container-section
  scan found no other ASCII or UTF-16LE `1.10.52` occurrence. This was not
  treated as the visible version and was not changed.
- `gui_get_sw_version` marker is raw `0x445CCC` / runtime `A0545CCC`.
  The separately identified `sw_version` path refers to the version string at
  raw `0x4361D0`; it is not proven to feed About and neither location was
  changed. Only the Build-row `2748r` byte at raw `0x441ADF` changed.

The candidate was made from the independently verified local-busy raw
`6b6bffb49acb49c5c2f34b4f3fe978b94eca5525afa414866fd3c401b7fd76cd`.
The marked raw is 7,491,432 bytes, SHA-256
`38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`.
The deterministic marker script checks the full input SHA/size, exact
surrounding Build-row bytes and exact old marker, requires exactly one match,
refuses overwrites, and enforces a one-byte diff at `0x441ADF`.

## Container

Output:
`Z:\opencode\yi-localbusy-v2-2749r-20261219-r4.experimental.bin`

- Size: 59,188,220 bytes
- SHA-256: `b359b100831e3d888a87cd8afdbc333ab7eacd1404b8fc51a612c8f2c254a716`
- RTOS payload offset: `423424` (`0x67600`), length 7,491,432
- Re-extracted RTOS SHA-256: `38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`

Build used the existing pinned `amba_fwpak_yi.py` from revision
`e47664877c910b7b4039f4f425ae09397b3a3e4d`, SHA-256
`239d7831d8bfe9dd72a19f977c6e3c6317aafa22bbc99abdf14cff2caafd8fc2`,
under Python 3.12.3. Before replacing RTOS, unpack/repack control was
byte-identical to the exact parent `429728b6…` container. The final image was
then unpacked again; all nine nonempty `.a9s` sections were byte-compared:
only `_part_lrtos.a9s` differs and it exactly equals the marked raw. Every
section header's fields and padding except its CRC remain unchanged, including
version `256.0` and build date `2018-06-22`. BST, BLD, FW_UP, FDT, DSP, ROMFS,
LNX, and RFS remain byte-identical.

Independent structural verification passed per-entry CRC32, cumulative CRCs,
main CRC, final CRC and layout/length checks using the existing
`check_image_container.inspect` implementation. Outside the RTOS payload,
only the eight documented checksum fields changed: main, RTOS entry CRC,
final CRC and five cumulative table CRCs. The candidate's top cumulative CRC
is `1993528F`; final checksum is `841B82AC`.

## Integrity/signature boundary

The pinned packer format structures were examined: outer module header is
model name + CRC32; table entries are length + cumulative CRC32; each 256-byte
section header has CRC32, version, build date, length, load address, flags,
magic, flags2 and padding. The trailing 20-byte structure is fixed post-file
data plus final CRC32. There is no signature field or signing operation in
this format/packer, and the build changed no updater logic or metadata.
Historical project records report that the exact parent `429728b6…` image was
accepted in the owner's prior update. This is evidence for the existing
container/update path, not a test of this newly built image.

No signing key or device-side cryptographic verification procedure is known
from the inspected format/toolchain; this result does not claim cryptographic
authentication. No signature was removed, forged, bypassed, or modified. The
new image was not installed or tested on a device. All work was offline;
nothing was written to a camera or card.

## Reproduction and artifacts

```powershell
py -3 -B experiments/usb-mode/results/mark-localbusy-v2-20261219.py `
  Z:\opencode\yi-rtos-523634af-localbusy-v2-candidate.a9s `
  --out Z:\opencode\yi-localbusy-v2-2749r-marked-repro.a9s

py -3 -B experiments/usb-mode/results/build-marked-container-20261219.py `
  --stage Z:\opencode\marked-container-build-20261219-repro `
  --out Z:\opencode\yi-localbusy-v2-2749r-repro.experimental.bin
```

Both commands refuse existing output paths. The build stage retains complete
unpack, control-pack, candidate-pack and candidate-unpack logs outside the
repository at `Z:\opencode\marked-container-build-20261219-r4\`. The complete
section inventory, hashes, CRC status, offsets and output manifest are in
`marked-container-manifest-20261219.json`.

Scripts and artifacts:

- `mark-localbusy-v2-20261219.py` — deterministic one-byte raw marker.
- `version-marker-inventory-20261219.py/.json` — reproducible inventory of
  literal/UTF-16 candidates across the exact parent container sections and
  candidate RTOS.
- `build-marked-container-20261219.py` — control repack, canonical pack,
  structural/CRC validation, final extraction and byte comparison.
- `marked-container-manifest-20261219.json` — full output manifest.

This is a verified **offline experimental container**, not an installation
candidate approval or device-ready firmware. No original container, dirty
generator, other payload, camera or device was modified.
