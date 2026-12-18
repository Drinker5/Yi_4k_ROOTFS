# Patch-slot provenance review — 2026-12-19

> **Update:** this was the initial cave-oriented review. Its "slot not
> confirmed" conclusion is superseded by
> [layout-audit-20261219.md](layout-audit-20261219.md), which executes the
> exact generator in an isolated `keystone-engine==0.9.2` venv, measures all
> 52 bodies and confirms a 108-byte tail in existing window 5
> (`VA=A064E48C`, raw `0x54E48C`). It also produced a separate raw candidate;
> no firmware container was made.

## Decision

**BLOCKED: no confirmed executable raw-image slot can be assigned to the
busy-provenance prototype.** Its `CAVE=0xa2002000` exists only in Unicorn's
scratch map. There is no raw-file-backed executable mapping, allocator
exclusion, or lifetime proof for it. Current generator regions are already allocated to the 52
integrated hooks. Do not emit/package a firmware candidate based on this
prototype; this report is preparation only.

## Exact input and candidate

Input `F:\TEMP\opencode\yi-rtos-523634af.experimental.a9s` is pinned in the
candidate script and the 077/080 records to SHA-256
`523634af1198d5929cd7e5542fde6e5e95c16016d26789c72fd21ff56acae4c7`,
size 7,491,432 (`0x724f68`) bytes. `experiments/usb-mode/results/busy-provenance-20261219-candidate.py`
sets:

```py
BASE=0xa0100000
END=0xa2000100
CAVE=0xa2002000
u.mem_map(BASE,0x2000000)
u.mem_write(BASE,b)
```

The Unicorn map is `[A0100000,A2100000)`, not the complete firmware memory
layout. Since `CAVE >= END` and the input raw ends at `A0824F68`, writes at
`A2002000` are not serialized into the raw. Candidate code defines a 12-byte
busy stub, 8-byte acquired stub and 32-byte caller stub, at `CAVE`, `CAVE+20`,
`CAVE+40`; nominal total 52 bytes, with separated chunks. No raw offset exists
for this scratch address. The trace at
`experiments/usb-mode/results/busy-provenance-20261219-candidate.trace.txt`
explicitly calls it an emulator-only cave and does not claim placement.

## Current generator and real map

The actual checked-in generator is `experiments/usb-mode/rtos_link.py`.
`Section` selects six raw-backed intervals and advances a cursor independently
per interval; it rejects unaligned, out-of-section and overlapping writes.
`integrated()` requires block indices `0..51`, unchanged raw length and
preserved vector/dispatch bytes. `stop_ack.py` installs shared hook bodies
through this linker. These are not blank reservations: they are the current
52-hook layout. The six nominal half-open windows and corresponding raw
offsets (`VA - A0100000`) are:

| Runtime VA window | Raw offset window | Length |
|---|---:|---:|
| `[A03D2800,A03D3000)` | `[0x2d2800,0x2d3000)` | `0x800` |
| `[A03D4900,A03D4970)` | `[0x34900,0x34970)` | `0x70` |
| `[A03D4990,A03D4B10)` | `[0x34990,0x34b10)` | `0x180` |
| `[A03D4B30,A03D4D70)` | `[0x34b30,0x34d70)` | `0x240` |
| `[A03D4DA0,A03D4F80)` | `[0x34da0,0x34f80)` | `0x1e0` |
| `[A064E400,A064E700)` | `[0x54e400,0x54e700)` | `0x300` |

Capacity is 0xD30 bytes total in the declared windows before actual occupancy.
The confirmed reservation available for an additional 52-byte block under the
current 52-hook integration is **not established**: allocator cursors advance
by the actual body lengths and `integrated()` rejects adding an unregistered
block. A possible measured tail slack is not automatically reserved for a new
hook; actual final cursors must be measured from exact generator output, and
any code address must remain in-range and included in re-link validation.

The scratch address does not map to any raw offset using the existing
`A0100000 + raw_offset` rule. If forced into that rule, it would correspond to
offset `0x1ff00000`, beyond the raw end `0x724f68`; the exact experimental
container/runtime text descriptor is only `[A0100000,A064F000)` (length
`0x54f000`). The input raw length ends at runtime-address equivalent
`A0824F68` under the linear file overlay, but that tail is not established as
executable text: the verified text descriptor ends at `A064F000`, and the
following regions include distinct mappings/types.

The declared Unicorn cave `A2002000` is numerically below the runtime pool
`[A2100000,A3100000)`, but still outside text and outside
the raw. Therefore the exact blocker is lack of a file-backed/executable
mapping, not evidence that the cave aliases that pool. The known pool
`[A2100000,A3100000)` is separately unavailable for fixed code placement:
it is an application allocator pool, not a static firmware cave.

## Occupancy and late mappings

Byte inspection on the exact experimental raw counted nonzero bytes in the
current windows, but this is descriptive only and does not prove free capacity:

| Raw offset | Nonzero bytes | Zero bytes |
|---|---:|---:|
| `0x2d2800..0x2d3000` | `0x675` | `0x18b` |
| `0x34900..0x34970` | `0x65` | `0x0b` |
| `0x34990..0x34b10` | `0x15f` | `0x21` |
| `0x34b30..0x34d70` | `0x207` | `0x39` |
| `0x34da0..0x34f80` | `0x1b0` | `0x30` |
| `0x54e400..0x54e700` | `0x76` | `0x28a` |

Existing linker cursors, direct branch reach, and role-specific occupancy
must govern any additions, not zeros. The six windows are inside the RTOS text
descriptor and share pages/areas used by existing trampoline code/state. The
nearest nominal region is not proven to have an unassigned contiguous 52-byte
tail.

The current memory evidence is tied to this exact experimental SHA:

- `docs/experiments/078-память-патча-и-поздние-отображения.md` documents the
  actual callback text descriptor `[A0100000,A064F000)`, physical
  `[00100000,0064F000)`, and late aliases/restores.
- `experiments/usb-mode/results/memory-inventory-20261216/late-maps-fdt.json`
  records the exact RTOS hash, text descriptor, seven late phases, mappings
  and empty observed overlapping-write list. Those phases validate preservation
  of prior patch intervals, not a new cave at `A2002000`.
- `docs/experiments/080-итог-проверки-памяти.md` gives owner boundaries and
  exact patch spans; the final verifier confirms late RTOS/Linux context and
  restore behavior for those spans.
- `experiments/usb-mode/results/memory-backup-provenance-20261217/combined-run.log`
  verifies actual backup/restore destinations. It does not allocate or
  preserve a new trampoline cave.

No evidence examined establishes any later mapping that turns `A2002000` into
raw-backed executable text. The application pool is an explicit allocator
owner; the scratch page at `A2000000` is neither reserved in the RTOS raw nor
covered by the text descriptor. The fact that no late write overlaps the
existing six patch spans cannot be generalized to an unregistered location.

## Candidate distinction / image identity mechanism

Existing builder `experiments/usb-mode/build_rtos_image.sh` takes a raw
section and expected SHA, checks exact size, unpacks the source container,
replaces only `parts/_part_lrtos.a9s`, repacks, unpacks again, and byte-compares
the RTOS and all other sections. Its success message is generic; it does not
provide a separately audited in-firmware version marker. The RTOS section
header (`_part_lrtos.a9h`) includes `version=256.0` and `build_date=2018-06-22`;
the repacker's generated timestamp is a host-time comment and is not a
reliable intentional candidate marker. Container SHA-256 is externally
distinguishable, but is not a marker readable from the running camera.

Thus, no checked-in, intentional runtime marker mechanism was found in the
existing generator/build flow. A future candidate needs an explicit,
validated marker decision (for example a deliberate version/date field only
if consumer compatibility is proven, or a separately identified RTOS code/data
marker with reader and regression checks). Do not treat generated header
timestamps or the final file hash as an in-device version marker.

## Next required proof

Before any real-byte candidate can be considered, extend the exact generator
offline to place the 52 bytes in a concrete raw-backed interval and prove all
of the following together: section/byte offsets; contiguous capacity remaining
after all 52 current hooks; no overlap with each hook/trampoline/state or
vector/dispatch/restore spans; direct branch reach from all three redirect
sites; exact memory descriptor and late-alias/restore preservation for that
new span; and final relink/container round-trip checks. Alternatively, reserve
a new memory/text area and update layout/mapping explicitly. Current evidence
supports neither an unclaimed slot at `A2002000` nor an implicit expansion of
the raw section.

No source generators, input RTOS, container, or existing research files were
modified. No firmware candidate was emitted.
