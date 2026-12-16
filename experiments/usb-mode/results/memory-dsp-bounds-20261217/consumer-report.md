# DSP consumer bounds: A064F0E0 / A06550C0 (updated with raw-object length)

Binary `_part_lrtos.a9s` SHA-256 `c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141`. Ghidra raw offsets map to runtime VA by adding A0100000.

## Object contract and DSP table

The raw object at runtime A064F0E0 (Ghidra raw 0x54F0E0) begins with words `{A06550C0, 0x10, 0x0F, ...}`; its field at +0x20 is also 0x0F. The table at A06503A0 (raw 0x5503A0) begins with 8-byte pointer/length pairs. Its fixed buffer pairs, decoded little-endian from the saved raw bytes, are:

| table offset | buffer start | length | end (exclusive) |
|---:|---:|---:|---:|
| +0x00 | A2080000 | 0x80000 | A2100000 |
| +0x08 | A06520C0 | 0x1000 | A06530C0 |
| +0x10 | A065B8E0 | 0x1000 | A065C8E0 |
| +0x18 | A065C8E0 | 0x1000 | A065D8E0 |
| +0x20 | A06550C0 | 0x800 | A06558C0 |
| +0x28 | A0688CE0 | 0x400 | A06890E0 |
| +0x30 | A069A5E0 | 0x800 | A069ADE0 |
| +0x38 | 0 | 0 | unused/null |
| +0x40 | A0699DE0 | 0x800 | A069A5E0 |
| +0x48 | A064F140 | 0x1000 | A0650140 |

The word at table +0x60 is `0x725`, a flags/control word, not a pointer/length pair. Later words include pointers A06507E0, A064F0E0, A0650820, A06502E0; these are pointer references/control entries, not additional fixed buffer pairs in this region. A064F0E0 +0 contains A06550C0 and +4 contains `0x10`, +8 contains `0x0F`, consistent with 16 descriptor slots with max index 15. The actual fixed pair at A06503A0+0x20 gives the positive buffer contract for A06550C0: `[A06550C0,A06558C0)`, length 0x800 (16 × 0x80-byte slots). Maximum address is A06558BF; it lies above A064F000.

## RTOS path and limits

FUN_001b498c assigns `_DAT_a064f0e0 = FUN_003a3b24(0xa06550c0)`, then sets up pointers into A06503A0 and passes the translated table pointer through the DSP boot-register structure. FUN_003a3b24/FUN_003a3bd4 translate addresses through configured mapping ranges; they do not themselves copy or clear buffers. FUN_003a2b14 writes pointer arguments into DSP control structure `+8` fields, and FUN_003a2b58 sets control marker words. The RTOS evidence therefore gives a positive ownership/bounds statement for the fixed DSP buffers: every non-null fixed pointer/length pair listed above has a lower bound greater than A064F000, including the A06550C0 object buffer. It does not claim that arbitrary or faulty DSP firmware respects those descriptors; proving actual DSP-side writes would require examining the specific DSP binary.

The RTOS descriptor walker rooted at A065C8E0 separately uses records spaced 0x80 apart and lengths in descriptor fields, with lengths rounded down to 0x80 units. Its observed code reads those regions to log values; it does not supply a larger write extent for A06550C0.

## Reproduction / evidence

## Dynamic buffer supplier (additional trace)

The raw null pair at table +0x50 is populated at runtime; it must not be
treated as permanently unused. `consumer-init.json` sets A06503F0/F4 from
input+0x0C/+0x10. `consumer-caller.json` shows A02C6578 forwards that input.
`consumer-config-supplier.json` shows A04718A4 builds the input structure:
input+0x0C=A19CA710, input+0x10=A19CA714. These are precisely the reservation
words whose stock and late suppliers were traced in
[late-setters.md](../memory-heapmem-20261217/late-setters.md).

The ordinary pair A3100000/1E000000 describes [A3100000,C1100000).
The temporary display pair A44CE000/1CC32000 describes
[A44CE000,C1100000). Both begin above patch text; mixing the two known
whole-word values still begins at/above A3100000 and cannot wrap. The initial
zero pair has zero length. Hence the dynamic descriptor contract also does
not include patch memory; a raw-zero-only argument would have been insufficient.

The separate input+4/+8 copied to DSP boot words comes from A19CA708/70C,
initialized from the control buffer allocated in the A2100000..A3100000 pool
(initial size20000). These are not pointers into patch text either. Actual
faulty/out-of-contract DSP execution is not proven absent by RTOS descriptors;
this evidence establishes the declared owners and extents passed by stock RTOS.

`consumer-object.json` and `consumer-dsp-table.json` are the source bytes; `consumer-decoded.json` is their machine-decoded output. Decompilation JSONs remain `consumer-init.json`, `consumer-3a2b14.json`, `consumer-3a2b58.json`, `consumer-3a3b24.json`, and `consumer-3a3bd4.json`.
