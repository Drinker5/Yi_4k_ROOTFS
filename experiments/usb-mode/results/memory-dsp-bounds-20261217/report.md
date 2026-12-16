# DSP/FIFO initializer bounds (2026-12-17, corrected machine decode)

Binary `_part_lrtos.a9s`, SHA-256 `c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141`; raw offsets; runtime VA = A0100000 + raw offset. Raw Ghidra bytes are in the adjacent JSON files. `decode-records.py` decodes fields with `struct.unpack_from('<I', ...)`; machine-decoded output is `decoded-records.json`.

## Exact call and loops

FUN_001b4404 (runtime A02B4404) starts `iVar3 = A0651A40`; it calls `FUN_002bc458(iVar3)`, then reads target pointers from descriptor offsets +0x50/+0x54. If byte +0x4A is nonzero, it performs `count` iterations of three word stores at the +0x50 target, advancing by `byte(+0x49) * 0x80`. It then always performs three word stores at the +0x54 target. Descriptor increments by 0x58 and loop stops when incremented address is A0651AF0, so exactly A0651A40 and A0651A98 are processed. A separate explicit `FUN_002bc458(A06504A0)` follows; then the decompiled explicit branch uses global `_DAT_a06504d4` (descriptor +0x34) as target for three stores; raw value A0688CE0.

| descriptor | +49 stride units | +4A count | +50 target / repeated stores | +54 target / 3 stores |
|---|---:|---:|---|---|
| A0651A40 | 0x20 | 3 | A06520C0, starts A06520C0/A06530C0/A06540C0, final max end A06540CC | A065A8C0 .. A065A8CC |
| A0651A98 | 0x20 | 3 | A065C8E0, starts A065C8E0/A065D8E0/A065E8E0, final max end A065E8EC | A067FAE0 .. A067FAEC |
| explicit A06504A0 | n/a | n/a | not used by repeated loop; +0x50=A0652020 (but that field is ignored here) | +0x34=A0688CE0 is the explicit branch target; +0x54 is raw scalar 0x80 and is not the target used in that branch |

## A064Fxxx object and mutable conversion

A064F0E0 is **not** a +0x54 target. It is descriptor A0651A98 +0x38. Nearby fields: A0651A98 +0x34 = A06550C0; +0x38 = A064F0E0; +0x3C = A06503B8. FUN_001b498c explicitly assigns `_DAT_a064f0e0 = FUN_003a3b24(0xa06550c0)`, so the static object/input at A064F0E0 is converted and stored as a runtime alias. The descriptor's +0x34/+0x38/+0x3C fields are not written by the three-word operations described above. The evidence here establishes no clear/copy extent crossing below A064F000; it does not prove that arbitrary downstream consumers of the converted object never write there.

## Clear bounds

The mutex call is exactly `FUN_002bc458(iVar3)`, passing the descriptor base itself. FUN_002bc458 calls `FUN_003f8dec(param_1, 0, 0x34, 0x34, ...)`; hence the clear ranges are [A0651A40,A0651A74), [A0651A98,A0651ACC), and [A06504A0,A06504D4). All are above A064F000. None of the observed repeated/three-word target writes falls below A064F000, and none reaches A064E000. FUN_001b45b4 only does timeout waits and switch dispatch in its decompilation.

## Evidence files

`get-program-info.json`, `read-551a40.json`, `read-5504a0.json`, `decompile-1b4404.json`, `decompile-2bc458.json`, `decoded-records.json`, `decode-records.py`.

