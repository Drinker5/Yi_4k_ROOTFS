# Layout audit — local busy adaptor v2 — 2026-12-19

## Result

**A 0x6c-byte aligned slot is confirmed** in the existing sixth linker window,
without moving any of the 52 hooks or extending the established text mapping:

- Slot VA `[A064E48C,A064E4F8)`.
- Exact raw offset `[0x54e48c,0x54e4f8)`, length `0x6c` (108 bytes).
- Parent reserved window `[A064E400,A064E700)` / raw
  `[0x54e400,0x54e700)`.
- The existing generator places 9 of 52 bodies in this window, occupying
  `[A064E400,A064E48C)` (`0x8c` bytes). Its next cursor is exactly
  `A064E48C`; remaining linker-reserved tail is `0x274` bytes. The v2 adaptor
  uses the first `0x6c`; `0x208` remains.
- The complete slot is zero in the exact experimental input, matches no
  generator body or redirect write, and all 52 generator body byte sequences
  match the existing experimental raw at their measured addresses.
- The window and slot lie inside the experimentally verified text mapping
  `[A0100000,A064F000)` (same physical offset by `VA=A0100000+raw_offset`).

This is not a claim that arbitrary zero-filled memory is free. Provenance here
is the declared `rtos_link.py` reserved region, cursor allocation after the
exact 52 generated bodies, byte-for-byte match against the pinned integrated
raw, disjoint write intervals, and mapping evidence.

## Exact reproducibility environment

Isolated venv: `Z:\opencode\yi-layout-audit-venv`.

- Python `3.12.3` (MSC v.1938 x64)
- `keystone-engine==0.9.2` (`import keystone`; package provides the required
  import). No project requirements, system Python, or WSL packages changed.
- Generator imports the rest of the repository's existing standard-library
  modules; the new environment is only for this audit.

Installation:

```powershell
py -3.12 -m venv Z:\opencode\yi-layout-audit-venv
Z:\opencode\yi-layout-audit-venv\Scripts\python.exe -m pip install --disable-pip-version-check --no-input keystone-engine==0.9.2
Z:\opencode\yi-layout-audit-venv\Scripts\python.exe -B experiments/usb-mode/results/layout-audit-20261219.py
```

The generator is pinned to stock input by
`experiments/usb-mode/pipe_unlock.py` and correctly refuses the experimental
raw as a generator base. The audit therefore:

1. Verifies the examined experimental raw
   `F:\TEMP\opencode\yi-rtos-523634af.experimental.a9s`, size 7,491,432,
   SHA-256 `523634af1198d5929cd7e5542fde6e5e95c16016d26789c72fd21ff56acae4c7`.
2. Uses the exact extracted stock RTOS
   `F:\TEMP\opencode\yi-stock-fw-extract-e76327547efd4a2db71210b8a6bc2ed5\out\parts\_part_lrtos.a9s`,
   SHA-256 `c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141`,
   because that is the enforced input to the current generator.
3. Runs the current link sequence in memory; it writes no files and does not
   package a container. Every generated body is then matched byte-for-byte
   against the corresponding bytes in the experimental raw.

## Measured interval map

All intervals are half-open, A32 word aligned, and fully inside the exact
text descriptor. `Bodies` gives the number of generated body blocks. Body
starts/ends and SHA-256 values for each of the 52 entries are in
`layout-audit-20261219.json`.

| Window | Runtime VA | Raw offset | Bodies | Used | Cursor / tail start | Contiguous tail |
|---:|---|---|---:|---:|---|---:|
| 0 | `[A03D2800,A03D3000)` | `[0x2d2800,0x2d3000)` | 20 | `0x7fc` | `A03D2FFC` | `0x4` |
| 1 | `[A03D4900,A03D4970)` | `[0x2d4900,0x2d4970)` | 3 | `0x6c` | `A03D496C` | `0x4` |
| 2 | `[A03D4990,A03D4B10)` | `[0x2d4990,0x2d4b10)` | 3 | `0x178` | `A03D4B08` | `0x8` |
| 3 | `[A03D4B30,A03D4D70)` | `[0x2d4b30,0x2d4d70)` | 9 | `0x238` | `A03D4D68` | `0x8` |
| 4 | `[A03D4DA0,A03D4F80)` | `[0x2d4da0,0x2d4f80)` | 8 | `0x1e0` | `A03D4F80` | `0x0` |
| 5 | `[A064E400,A064E700)` | `[0x54e400,0x54e700)` | 9 | `0x8c` | `A064E48C` | `0x274` |

Audit invariants passed: exactly 52 blocks with indices `0..51`; every body
aligned and within its own generator window; all recorded writes are
non-overlapping; no body or redirect intersects the selected `0x6c` slot;
all 52 generated bodies match the input raw. The slot itself has SHA-256
`77133f431d5e12dd850002c0d3d4e0fecbe3a7a699d604dc8c5eae9976e1d260`
(108 zero bytes), but this is corroborating byte state, not the reservation
argument.

## v2 branch and callsite checks

The prototype requires 108 bytes, 27 A32 words, alignment 4, busy entry at
`+0x50`. At `C=A064E48C`:

| Branch | Source | Destination | PC+8 displacement | Result |
|---|---:|---:|---:|---|
| callsite BL | `A03D4EDC` | `A064E48C` | `+0x2796c8` | aligned, in signed imm24 range |
| conditional busy | `C+0x10` | `C+0x50` | `+0x38` | aligned, in range |
| conditional busy | `C+0x20` | `C+0x50` | `+0x28` | aligned, in range |
| acquired continuation | `C+0x34` | `A03D4C40` | `-0x2799a8` | aligned, in range |
| busy/fatal continuation | `C+0x68` | `A0128560` | `-0x5246dc` | aligned, in range |

A32 B/BL uses signed imm24 shifted by 2 from PC+8, range
`[-0x02000000,+0x01fffffc]`. The untouched experimental callsite bytes are
`dd25f9eb`, exactly the v2 expected value and not a write registered by the
52-hook generator. The deterministic raw patch script will replace only that
4-byte callsite and the measured 108-byte tail; wrapper bytes remain outside
the diff.

## Separate raw-section candidate

No firmware container is produced. Deterministic patch script:
`experiments/usb-mode/results/local-busy-adaptor-v2-raw-patch-20261219.py`.
It verifies full input hash and size, exact expected callsite bytes, all-zero
slot bytes, A32 branch constraints, and refuses an existing output. It writes
a new raw section, then verifies readback, same length, and that every changed
byte falls in this exact whitelist:

```text
raw [0x2d4edc,0x2d4ee0)  expected dd25f9eb; replacement 6ae509eb
raw [0x54e48c,0x54e4f8)  expected 108 zero bytes; new 108-byte adaptor
```

Candidate path:
`Z:\opencode\yi-rtos-523634af-localbusy-v2-candidate.a9s`

Reproduce the candidate (choose a new, nonexistent output path; the script
refuses overwrite):

```powershell
Z:\opencode\yi-layout-audit-venv\Scripts\python.exe -B `
  experiments/usb-mode/results/local-busy-adaptor-v2-raw-patch-20261219.py `
  F:\TEMP\opencode\yi-rtos-523634af.experimental.a9s `
  --out Z:\opencode\yi-rtos-523634af-localbusy-v2-candidate-repro.a9s
```

The script was run twice to distinct fresh paths; both outputs had identical
SHA-256. Full stdout is outside the project at
`Z:\opencode\layout-audit-20261219-candidate.log` and
`Z:\opencode\layout-audit-20261219-repro.log`.

- size: 7,491,432 bytes
- SHA-256: `6b6bffb49acb49c5c2f34b4f3fe978b94eca5525afa414866fd3c401b7fd76cd`
- adaptor payload SHA-256:
  `763a358e1b51aefb502ab2a1a0e296ecab5683637468d34fd70e51b3e5fea7cb`
- 85 bytes differ (some payload bytes equal original zero bytes); **zero**
  differences outside the two whitelisted ranges.

Independent bytewise verification compared the complete input/output sections,
confirmed exact equal lengths, checked every changed offset against the
whitelist and confirmed zero out-of-whitelist differences. This is only an
offline raw candidate, not an assembled firmware image, installable package,
or device-ready build. No camera, original image, container, generator, or
existing dirty file was modified.
