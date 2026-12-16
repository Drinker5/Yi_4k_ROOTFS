# Ghidra raw notes

Program: `_part_lrtos.a9s`, ARM:LE:32:v7, SHA256 `c1cde4bc...`; Ghidra addresses are file offsets. Runtime VA = `0xA0100000 + offset`.

## Calls actually inspected
- `get_function_by_address(0x0054e300)`: FUNCTION_NOT_FOUND.
- `get_function_by_address(0x0054e700)`: FUNCTION_NOT_FOUND.
- `read_memory(0x0054e300,128)`: all zero.
- `read_memory(0x0054e700,128)`: all zero.
- `read_memory(0x002d2800,128)`: all zero.
- `read_memory(0x002d3000,64)`: starts with eight ARM words `E59FF038`, then zeros.
- `get_function_by_address(0x000bdee0)` and `decompile_function_by_address(0x000bdee0)`: `FUN_000bdee0` is a decompression routine writing caller-provided output buffer; unrelated to startup pool bounds. Raw decompilation must be captured separately if needed.
- `get_function_by_address(0x000fb300)`: FUNCTION_NOT_FOUND; no reset function located yet.

## Interpretation
Cave A064E400 corresponds to file offset 0x54E400. The cave neighborhood samples are padding, but this alone does not establish runtime ownership or pool bounds. No positive startup heap bound established. Need locate startup entry around the corrected offset for runtime VA A0FB3000: offset 0x00EB3000 (not 0xFB3000), then trace clear loops and allocator setup. Do not infer free writable RAM from zero bytes or absent functions.
Ghidra RTOS FDT fixup follow-up. Program raw RTOS SHA256 c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141 (VA=A0100000+offset).
FUN_002cd548 (runtime A03CD548), caller from FUN_002cd86c callsite offset2cd9d8/runtimeA03CD9D8. It creates/copies FIT/boot payload then calls FUN_002ce114 at 0x2cd6c4, then calls FUN_002cdfd8 at 0x2cd72c.
FUN_002ce114 adds/sets chosen bootargs property from param_2 string: FUN_002ce4f4(node, "bootargs"); if param_2 nonempty writes string length+1 using FUN_002ce988.
FUN_002cdfd8(parent fdt,param2,param3,param4,param5): sets memory/reg to big-endian param2,param3 as 8-byte start,size; sets device_type="memory". It also locates chosen node and writes second reg using param4,param5.
Exact call in FUN_002cd548: param2 = _DAT_a14452cc (unless _DAT_a1445328==1 then subtract 0x40000000); param3=_DAT_a14452bc; param4=FUN_003a3b24(0xa0100000); param5=0x3bf00000.
Callers of FUN_002cdfd8: exactly FUN_002cd548 callsite 002cd72c.
FUN_002cd548 callers: FUN_002cd86c callsite 002cd9d8.
Raw FDT DTB default facts saved separately in dtb-summary.txt. This function proves runtime fixup does replace default memory reg and chosen reg, but exact runtime values require globals _DAT_a14452bc, _DAT_a14452cc, _DAT_a1445328, and FUN_003a3b24(0xa0100000) runtime return. Ghidra static decompile alone does not establish those runtime values.
Ghidra address-space limitation for A144 globals: program is raw RTOS mapped offsets 0x00000000..0x00724f67. Requested runtime globals A1445200..A1445400 are outside this image because VA=0xA0100000+offset; naive Ghidra address 0x01445200 is unmapped. Therefore no raw ARM MOVW/MOVT producers for those runtime globals can be searched in the RTOS section by xref here; they are external RAM/other binary state. Prior FDT fixup trace FUN_002cd548 passes _DAT_a14452cc and _DAT_a14452bc and conditional subtract; values remain unknown. Mapper A03D00A4 corresponds offset 0x002D00A4 and should be queried separately. This was not queried in this turn.
