# Ghidra MMU mapping trace (2026-12-16)

Program: `_part_lrtos.a9s`, raw ARM LE v7, SHA-256 `c1cde4bc...`, file-offset VA translation: runtime VA = `0xa0100000 + offset`.

## Findings

Ghidra `get_function_calls`:
- `FUN_003a41e8` (builder at runtime `0xa04a41e8`, file offset `0x3a41e8`) has one direct caller: `FUN_003a1d2c`, callsite offset `0x3a1d40` (runtime `0xa04a1d40`).
- `FUN_003a3fb0` has exactly two reported direct caller sites, both in builder: `0x3a427c` and `0x3a42a0`.

`FUN_003a1d2c` calls builder with argument 1, then continues boot via `FUN_003a4558(24000000,0)`, `FUN_003974a0()`, `FUN_00087e78()`, and further init. This establishes builder is on the boot path.

Decompile of builder: clears `DAT_003a43f8` for `0x4000` bytes and `0xa0b98000` for `0x1000`; calls optional callback from `_DAT_a06f22f0`; iterates descriptor array `_DAT_a06f22f4` for `_DAT_a06f22f8` entries, calling `FUN_003a3fb0` on each 16-byte entry; then calls same helper on descriptors at `0xa078c0fc` through `0xa078c13c` in 16-byte steps. It performs cache/TLB maintenance, writes TTBR0 via `coproc_moveto_Translation_table_base_0`, writes DACR via `coproc_moveto_Domain_Access_Control`, barriers, conditionally changes SCTLR.

Thus the consequential unresolved dynamic input is the descriptor array pointer/count at `0xa06f22f4/0xa06f22f8` and its contents, plus callback at `0xa06f22f0`; current static decompile does not resolve who populates these data or prove their intervals exclude patch caves. Helper maps descriptor VA ranges to section/page entries and allocates/clears L2 tables dynamically.

Offline `check_boot_image.py` only runs reset through runtime `0xa04a42ac` and asserts initial mappings for `0xa03d2000` and `0xa03d4000`; it does not execute this builder to completion or evaluate all descriptors. Therefore the initial-table test is insufficient evidence of post-boot patch mapping/preservation.

## Exact Ghidra excerpts

Builder: `FUN_003a41e8` at offset `0x3a41e8`.

```
FUN_003f8dec(DAT_003a43f8,0,0x4000,...);
FUN_003f8dec(0xa0b98000,0,0x1000);
if (_DAT_a06f22f0 != Reset) (*_DAT_a06f22f0)();
if ((_DAT_a06f22f4 != 0) && (0 < _DAT_a06f22f8)) { ... FUN_003a3fb0(iVar5); iVar5 += 0x10; }
for (puVar6=&DAT_a078c0fc; ... != 0xa078c13c; +0x10) FUN_003a3fb0(puVar6);
...
coproc_moveto_Translation_table_base_0(uVar3);
coproc_moveto_Domain_Access_Control(uVar4);
...
```

Caller `FUN_003a1d2c`:

```
FUN_003a41e8(1);
FUN_003a4558(24000000,0);
FUN_003974a0();
FUN_00087e78();
```

`check_boot_image.py` lines 58-70 and 72-82 provide the limited emulation scope and assertions.

## Limits / next proof needed

No claim that patch caves are overwritten. To close memory/MMU question, resolve the descriptor table and callback producers/initializers, run builder with actual runtime state (or reconstruct all its inputs) on patched image, then translate every patch VA through resulting L1/L2 tables and prove backing physical range lifetime and non-overlap with later clears/allocations. Static absence of additional callers is only Ghidra xref evidence, not proof against indirect dispatch.
