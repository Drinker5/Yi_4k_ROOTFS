# BLD: primary startup clear loops, bounded static evidence

Source `_part_bld.a9s` SHA-256 259ed36093252298186c7e39c5f3400ba307f44224aba467ab885da8e1e5cbd7, size 55676; A32 LE raw mapping 10000000..1000d97b, file offset VA-10000000. Ghidra imageBase=0 is metadata, not map base. Existing isolated read-only/noanalysis Ghidra pseudo-instruction export is used, not a fresh Ghidra or target run. The two loops have no callee, so no additional function decompile or callee semantic claim is needed. See BldOrdinaryFull.java, original Ghidra logs, raw-validation.log and validator.

## Inputs and selection
At 10000024 MRC reads an implementation-defined CP15 identifier and 10000028 AND r1,#3; 100000c4 BL 10000154 returns through 10000178 without writing r1 in its captured body. Assuming normal return, no exception or external modification, 100000c8 CMP r1,#0 sets flags and 100000cc BEQ 100000f4 selects this clear path for low two identifier bits zero. Otherwise it falls through to 100000d0 and is outside this bounded slice. Actual core entry, stack validity and CP15/runtime selection are not measured.

100000f4 LDR r0,[1000017c], raw literal `00164410`, gives 10441600; 100000f8 LDR r1,[10000180], raw literal `20204410`, gives 10442020. 100000fc BIC r1,#3 and 10000100 ADD r1,#4 form end-exclusive 10442024. These are raw initialization values, conditional on literal memory remaining identical at execution; writable mapping, successful stores and no intervention are assumptions. Registers r3..r12 are set to zero before the loop.

## Guards and both outcomes
At 1000012c `f81fa0e8` STMIA r0!,{r3-r12} writes 40 bytes before testing. 10000130 `002051e0` SUBS r2,r1,r0; 10000134 `280052e3` CMP r2,#0x28 defines flags for 10000138 `fbffffaa` BGE 1000012c using signed GE. Taken means signed remaining >=40; fallthrough means signed remaining <40. With these particular literals and successful accesses, 64 iterations write 2560 bytes and the BGE is taken 63 times; remaining r2=36. This is not a general pre-test zero-length loop.

1000013c `000052e3` CMP r2,#0 sets flags for 10000140 `0200000a` BEQ 10000150: zero remainder skips tail, otherwise falls through to 10000144. Exact selected literals give 36, so BEQ is not taken. At 10000144 `0800a0e8` STMIA r0!,{r3} writes four zero bytes; 10000148 `042052e2` SUBS r2,#4 sets flags for 1000014c `fcffffca` BGT 10000144 signed >0. Taken repeats, otherwise falls through to 10000150. For remainder 36 this is nine writes, BGT taken eight times, final r2=0 and r0=10442024. 10000150 `3c1a00ea` B 10006a48.

Thus under unchanged literals and successful memory writes, the static write range is [10441600,10442024), 2596 bytes; this does not prove that the entire BSS is covered, actual hardware mapping, nor runtime execution. For arbitrary modified literals the loop can have very different behavior and is not generalized here. Security/auth/crypto processing is outside this slice; 10002358 remains opaque.

## Verification
validate.py compares 37 instruction instances and 2 DATA words to source, mismatch 0 and TMode=0; independently decodes six direct A32 branch targets and computes 64 full plus 9 tail writes from literals. VALIDATE_EXIT=0; original Ghidra logs and script retained. BLD-01 remains PARTIAL: this single guard/loop input refinement does not fulfill the whole selected-path criterion. No Git, wiki, device, hardware, network or target execution.

## Проверка переноса

Артефакты и исходный отчёт:
`F:\TEMP\opencode\yi-preserved-20261219\bld-startup-clear-20261219\`.
Локально проверены **7/7** файлов manifest без расхождений; SHA-256
`SHA256SUMS.txt`: `d2f22d5df116c7077dd6aa1773b659d04da271bcfca6cd09cff465ca99d193d7`.
Это проверка идентичности артефактов, не наблюдение runtime.

## Переданная независимая сверка

По переданному результату `yi-verifier`: **PASS**, 7/7 хешей manifest
с указанным SHA-256, source hash и размер, 37 INS и 2 DATA без raw
mismatch. Сверены targets:
`0x100000c4: 220000eb → 0x10000154`,
`0x100000cc: 0800000a → 0x100000f4`,
`0x10000138: fbffffaa BGE → 0x1000012c`,
`0x10000140: 0200000a BEQ → 0x10000150`,
`0x1000014c: fcffffca BGT → 0x10000144`,
`0x10000150: 3c1a00ea → 0x10006a48`.

Арифметика: `2596 = 64×40 + 36 = 64×40 + 9×4`.
Достижение пути, возврат вызова, сохранность literals и успешность записей —
предпосылки; это не подтверждение runtime или полноты BSS.
