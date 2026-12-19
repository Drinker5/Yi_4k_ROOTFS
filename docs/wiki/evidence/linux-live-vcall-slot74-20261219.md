# Linux Live: conditional virtual-slot path, 2026-12-19

Read-only static evidence, source ELF SHA256 12ea459be057d8de91b5620495a63fee7bd12818cef4a43a6a8a48e0decbe916. Ghidra ARM:LE:32:v8 base 0x10000; decisive decoded instructions TMode=0. ELF RX PT_LOAD offset 0 VA 0x10000; file offsets checked from actual program headers. No runtime execution, camera or network. All recorded command exits 0.

## Address points and path

Constructor 0x149b0 loads literal at 0x14a44 = 0x59208 and writes it to object+0 at 0x149e0. Constructor 0x13c18 similarly writes 0x59008 from 0x13c9c. These are actual installed address points, not assumptions from a vtable symbol. The preceding two words at 0x59200/04 are 0 and 0x592b0; at 0x59000/04 0 and 0x590b0: consistent with Itanium-style offset-to-top/typeinfo header, but constructor stores directly establish the relevant address points independently of naming.

At address point +0x28: 0x59230 and 0x59030 both contain 0x2c3d8. At +0x74: 0x5927c contains 0x147e4 (raw e4470100); 0x5907c contains 0x13adc (raw dc3a0100). Even pointer values and inspected Ghidra instructions indicate A32, not Thumb. Slot 0x28 and slot 0x74 are distinct.

On the selected conditional route: 0x12a04 calls factory 0x14a48 or 0x13ca0 and passes its result to 0x2b7ac. Assuming a valid object and object+0x2c initially zero, 0x2b7ac links that exact pointer to the session head +0x30 or prior tail+0x38. 0x2baac initializes iterator from session+0x30; 0x2bac8 returns each node and follows node+0x38. 0x210f4 builds an array of those returned pointers, selects a non-null entry either as the sole track or by name, and reaches 0x2185c subject to the intervening control-flow and parsing guards in callers.txt. 0x217f8 loads vptr from selected r7, 0x21834 passes r7 in r0, 0x21850 loads [vptr+0x28], and 0x2185c blx r11. If the selected object retains the constructor vptr, this enters 0x2c3d8 on that same object, without subobject bias.

0x2c3d8 saves receiver from r0 to r4. When object+0x54 == 0 OR byte object+0x4c == 0, branches at 0x2c41c or 0x2c428 reach 0x2c458. There ldr lr,[r4], r0=r4, ldr r3,[lr,#0x74] at 0x2c468 raw 74309ee5, blx r3 at 0x2c46c raw 33ff2fe1. Subject to retained vptr this reaches 0x147e4 or 0x13adc respectively. Raw objdump shows calls 0x14810 -> 0x14564 and 0x13b08 -> 0x13990. These are static conditional edges, not observed runtime execution.

The material remaining guard is that the later request path must resolve the same session and select this attached node; that context is not runtime established. Also no proof there are no intervening vptr writes or lifetime changes. We do not claim a complete Live run, hardware behavior, or every callsite. Method names and full C++ object bounds remain inferred.

## Artifacts

trace.txt, callers.txt and list-flow.txt include Ghidra decompilation, instruction bytes, xrefs and TMode. validate-elf.py and raw-validation.txt check actual PT_LOAD mapping, pointer words and 1204 exported instruction instances with zero mismatches; repeated instances are not unique coverage. method-snippets.txt independently shows target ARM instructions. See exit.txt and SHA256SUMS.txt. Exact reproduce command: analyzeHeadless Z:\opencode\yi-live-ipc-20261219 LiveIpcIsolated -process liveMediaServer -readOnly -noanalysis -scriptPath <output> -postScript ConsumerTrace.java <output>\trace.txt 0x2c458 0x2cee0 0x2b7ac 0x149b0 0x13c18 0x14a48 0x13ca0; further arguments and program selections are in callers.txt and list-flow.txt. Run python validate-elf.py <output> after exports.

## Проверка переноса

Исходный документ и артефакты находятся в
`F:\TEMP\opencode\yi-preserved-20261219\linux-live-vcall-slot74-20261219-175328\`,
не рядом с этой копией. Пересчитаны **23/23** файла manifest, расхождений
нет; SHA-256 `SHA256SUMS.txt`:
`13e5cb9335068848badd62a850398f79c13f1469013eefdf192c0f940c5bfce8`.
Это проверка идентичности локальных артефактов, не runtime-свидетельство.
Условное статическое ребро уточняет прежний пробел в
[consumer-срезе](linux-live-media-consumer-20261219.md); фактические
условия его выполнения, идентичность сессии и lifetime остаются открыты.

## Переданная независимая сверка

По переданному результату независимый `yi-verifier`: **PASS** для 23/23
хешей артефактов manifest; SHA-256 ELF совпал, проверены два PT_LOAD.
Сверены raw bytes по VA `0x2c458=00e094e5`, `0x2c464=0400a0e1`,
`0x2c468=74309ee5`, `0x2c46c=33ff2fe1`; LE32-указатели
`0x5927c=e4470100 → 0x147e4`, `0x5907c=dc3a0100 → 0x13adc`,
`0x59230/0x59030=d8c30200 → 0x2c3d8`.
Граница этой независимой сверки — байты и LE32, не guards и не runtime.
