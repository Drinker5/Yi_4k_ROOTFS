# RTOS-01: selected static boot chain to RootTask

Source F:\TEMP\opencode\yi-preserved-20261219\yi-localbusy-v2-2749r-marked.a9s SHA256 38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9 size 7491432; raw map a0100000..a0824f67, offset=VA-a0100000. Ghidra BinaryLoader imageBase 0 is metadata, not memory-block base. ARM LE v7, all 1657 exported defined instruction instances TMode=0. No hardware, execution, network or runtime memory reads.

## Selected chain and conditions

At a0100000 A32 B -> a01000fc; actual hardware entry/vector base remains unproven. CP15 identifier low 2 bits distinguishes the primary path: a01001c4 BEQ -> a01001cc when r1==0, otherwise a01001c8 B -> a03bc218. On primary, literal values at a010022c/230 are a0fb3000/a1a51178; BIC 3 then ADD 4 gives zeroing end exclusive a1a5117c under the pictured loop. No assertion that this range is complete BSS. a0100228 B -> a03bc1b0, not BL. After prior opaque calls return, a03bc208 BL -> a03be040.

a03be040 contains comparison at a03be058 against f0f0f0f1. BEQ a03be05c skips optional calls to a03be078; the fallthrough calls them and rejoins a03be078 if they return. At a03be090 raw 72f8ffeb is an unconditional A32 BL to a03bc260. Correction to the prior wording: a03be090 itself is NOT a conditional BL; reaching it still depends on prior flow/returns. Opaque helper calls are not analyzed.

a03bc260 prepares object a144d9d8, name literal a060cb00 RootTask, priority fe, entry a02a7968, entry arg 0, stack a0a8d0a0, size from [a06f30e4] and autostart 1, then a03bc2b0 BL -> a03bc2bc. The source raw word [a06f30e4]=0x1000 is initial file content, not measured runtime RAM. Wrapper a03bc300 BL -> a03c4240. Validator guards include nonnull object/entry/stack, object size d8, overlap/existence checks, priority/core conditions and autostart <=1. On success a03c4410 is B -> a03bfc90, not BL.

Correction to prior table: a03c424c/4254 load the supplied stack size into r8, and a03c437c cmp r8,#0xc7 followed by a03c4384 movls r0,#5 and a03c4388 bls error tests unsigned size <= 0xc7, not size < 0x200. Thus this specific check accepts >=0xc8; other independent checks still apply. Root's initial raw size 0x1000 passes this check if the value is unchanged at runtime.

Constructor writes entry [task+44]=a02a7968 and arg [task+48]=0, materializes a03c0a74 in r1 and a03bfd5c BL -> a03c158c. It writes F=([task+10]&~7)-0x4c, [F]=1, [F+40]=a03c0a74, saved CPSR [F+4], and [task+8]=F; it sets task+98 bit 0x8000. With autostart nonzero, a03bfdd0 BL -> a03c17c4. Its full transient Ghidra-defined body is exported, but actual selection is not inferred solely from autostart.

Once initialization reaches a03be0c0 it B -> a03c08f4. Scheduler branch a03c0928 requires its per-core candidate pointer nonzero; a03c0958 falls back unless candidate+98 has bit 0x8000. To reach selected RootTask trampoline, additionally the scheduler must choose this exact task, the task/frame must remain intact, marker [F]=1 and task+0xa0=0: a03c099c consumes marker/CPSR, a03c09a4 BEQ is not taken, a03c09b4 BEQ reaches a03c09c8, whose LDM^ restores PC from F+40. For this frame that PC is a03c0a74, not the Root entry itself.

At a03c0a78 BL a03c0d4c, literal a03c0d78 gives a179630c; it returns current task from per-core array. To reach Root, this must be the same task and intervening calls/optional callback must return without changing its +44/+48. a03c0aa4 loads [task+44], a03c0aa8 loads [task+48], a03c0aac BLX r3; for the constructed Root object and unchanged fields this is a02a7968 with r0=0. The entry is even/A32. RootTask scheduling, real selected core, complete MMU, all boot behavior and runtime task success are NOT proven.

## Evidence and bounds

RtosBoot01Full.java exports the initial bounded a0100000..a0100228 pseudo-disassembly plus 12 transient Ghidra-created function bodies including auto-start a03c17c4; decompilation is included. Some Ghidra automatic bodies are overlapping/disjoint due to tail branches, so their extents are analysis artifacts, not definitive function boundaries; the requested selected-edge instructions are present. Linear START pseudo-decoding can include non-code words and is not evidence that every word executes.

validate-full.py confirms source hash/size/mapping; 1657 exported INS instances, 139 START pseudo instances and 9 DATA ranges compare byte-identical with raw, mismatch 0. INS instances include overlaps and are not unique coverage. It independently computes 18 chosen A32 branch targets and link bits from raw, and checks literal words. GHIDRA_EXIT=0 VALIDATE_EXIT=0 FULL_EXIT=0 FULL_VALIDATE_EXIT=0. See boot-export-full.txt, raw-validation-full.txt, logs and SHA256SUMS.txt. The RTOS-01 criterion is met for the documented selected conditional static chain and its instruction evidence, with the two corrections above and runtime/whole-boot limits explicit; no claim of actual boot.

Reproduce: analyzeHeadless Z:\opencode\storage-dcf-search-20261219 DcfIsolated -process yi-localbusy-v2-2749r-marked.a9s -readOnly -noanalysis -scriptPath <output> -postScript RtosBoot01Full.java <output>\boot-export-full.txt; then python validate-full.py <output>. No crypto/security paths were investigated; unexamined calls are opaque.

## Проверка переноса и статус плана

Исходный отчёт и артефакты:
`F:\TEMP\opencode\yi-preserved-20261219\rtos01-boot-export-20261219-185030\`.
Локально пересчитаны **16/16** файлов manifest без расхождений; SHA-256
`SHA256SUMS.txt`:
`33466f57a0e252b99e3f82adb0476bed2105363e3562f211c731eec2c2980391`.
Заявление исходного автора о выполнении критерия RTOS-01 выше не является
независимым аудитом: до него статус и baseline **7/20 = 35%** не повышаются.
На момент этой проверки RTOS-01 оставалась PARTIAL до отдельного вердикта;
последующий вердикт сохранён в ledger ниже.

## Переданная независимая сверка байтов

По переданному результату `yi-verifier`: **PASS байтов**, 16/16 хешей
manifest с указанным выше SHA-256; 1657 INS, 139 START и 9 DATA без raw
mismatch. `0xa03be090: 72f8ffeb` — cond E, BL target `0xa03bc260`.
В проверке stack: `0xa03c437c: c70058e3` — `cmp r8,#0xc7`;
`0xa03c4380: 04c09de5` — `ldr`, flags не меняет;
`0xa03c4384: 0500a093` — `movls r0,#5`;
`0xa03c4388: bcffff9a` — `bls 0xa03c4280`.
Этот PASS сам по себе не являлся DONE; последующий аудит сохранён ниже.

Последующее [ledger guards/возвратов](rtos-boot-guard-ledger-20261219.md)
дополняет выбранную цепь условиями runtime stack и list checks: после
нормального возврата создания результат не проверяется и `0xa03be098`
устанавливает `r0=1`. Достижение scheduler возможно после ошибки, но не
доказывает исполнения RootTask. Впоследствии передан независимый
[аудит ledger](rtos-boot-guard-ledger-20261219.md#переданный-независимый-аудит-критерия-rtos-01):
RTOS-01 eligible DONE для выбранной условной цепи; opaque calls и
сохранность frame не доказаны.
