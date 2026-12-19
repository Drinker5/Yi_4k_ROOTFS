# RTOS-01 validator and constructor-return guard ledger

Bounded continuation of prior boot-export-full.txt (SHA256 54198612a2571204702583395417fb5882642709ef5bacc15fcd8f6e9c076125), no new Ghidra session and no repeat of the boot inventory. Source raw SHA256 38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9 size 7491432; map a0100000..a0824f67, offset=VA-a0100000; imageBase=0 is metadata. condition-ledger.csv and selected-instructions.txt are primary detailed ledger/evidence.

## Exact root values and validator outcome

At a03bc2bc wrapper maps inputs into a03c4240: task T=a144d9d8; name=a060cb00; entry=a02a7968; entry argument 0; stack base B=a0a8d0a0; size S=runtime [a06f30e4] (source raw=0x1000 only); priority and second threshold both 0xfe; other argument 0; autostart 1; task object size d8. Wrapper passes r0-r3 and stack words per a03bc2dc..300.

To reach B a03bfc90 at a03c4410, all of these conditions must hold, with opaque calls returning and preserving required state:

1. a03c4250..427c: task nonzero and object size exactly d8; otherwise 0xe. Root constants pass.
2. a03c42c4..4368: N=[a17962fc], H=[a1796304]. The loop over up to N existing entries must terminate on valid links without T matching a checked entry; additionally at a03c4364 T must differ from the then-current r5, including when N==0 (r5 was loaded from H). Equality -> 0xe. N, head and link contents are runtime unknown.
3. For each tested existing entry, with B=a0a8d0a0 and E=(B+S-1) mod 2^32, neither B nor E may be in the unsigned half-open interval [entry+0xc, entry+0x10); a03c4310..4334 otherwise takes error path 3 (unless object equality yields e). These are endpoint tests, NOT a proof of complete disjointness and no separate overflow guard is assumed.
4. a03c436c..4378 entry and B nonzero, else 3. a03c437c..4388 S unsigned >0xc7, else 5. Raw initial S=0x1000 passes only if runtime value remains so.
5. priority fe <= ff, else f; priority fe >= second threshold fe, else 18; auto 1<=1, else 10 (a03c438c..43ac). Root constants pass.
6. qtask=a03c0d4c() != a1796c34, else 13. Then q1=a03c0d08(): if q1==0 pass; otherwise a second call q2=a03c0d08() must satisfy unsigned q2 > f0f0f0ef, else 13. qtask/q1/q2 are runtime results, and two q calls are not assumed equal.

## Constructor return to scheduler

When validator takes a03c4410, constructor initializes frame and object, with intermediate calls treated as opaque. List insertion has separate empty/nonempty branches a03bfd84..a03bfe18, both reach a03bfda8 if execution continues. With auto=1, a03bfdb0 branch is not taken; a03bfdc8 calls a03c1428 and a03bfdd0 calls a03c17c4(task). Neither call's r0 is tested there; a03bfdd4 calls a03c0d08, overwriting r0.

With q3 from that separate call, a03bfde0/e4 uses unsigned comparison q3>f0f0f0ef. If false it returns 0 at a03bfde8/ec. If true it executes the stores at a03bfe1c..5c, calls a03c0cec and a03c0e5c, then returns 0 at a03bfe68/6c. These calls and a03c17c4 must return and preserve task/frame as needed; their internal effects are not proven by this ledger. The disabled-autostart return exists but is not the selected Root input.

A normal return from validator or constructor propagates unchanged through a03bc304/308 and a03bc2b4/b8. At a03be094..098 the code forms r2 and sets r0=1 without testing the creation result, so even a validator error reaches this point if it returns normally. It repeatedly writes 1 to [a17962e4], tests [a17962ec] at a03be0a8/b0 and loops while nonzero at a03be0b4. Only when that runtime value is zero does it write 0 to [a17962e8], restore registers and B a03c08f4 at a03be0c0. Reaching scheduler does not prove Root creation or selection. For the selected successful-frame route, additionally assume all intervening opaque calls return and do not invalidate the relevant task/frame fields; actual effect is not established.

## Verification and criterion

make-ledger.py reads the saved primary export and exact raw, emits condition-ledger.csv and selected-instructions.txt with addresses, raw bytes and decoded immediate branch target/link/condition. Selected ranges contain 443 instruction instances, 323 unique addresses, 120 repeated instances, mismatch 0, A32 TMode 0. Source hash/size and mapping verified; LEDGER_EXIT=0. No fresh Ghidra invocation or previous manifest modification was made. Runtime RAM and opaque callee semantics remain unknown.

The RTOS-01 plan wording requires instructions, addresses and conditions for the selected chain and explicit unproven runtime choices/mapping. This ledger supplies the previously missing validator and return-path conditions with opaque assumptions; it does not prove the assumptions or the internal semantics of every external call. Whether the owner accepts the documented opaque boundaries for DONE remains a project decision; if a stronger criterion requires proof of each callee's effects, that stronger criterion is not met here. No hardware, execution, security or crypto path work.

## Проверка переноса

Исходный документ и артефакты:
`F:\TEMP\opencode\yi-preserved-20261219\rtos01-guard-return-ledger-20261219-185638\`.
Локально проверены **6/6** файлов manifest без расхождений; SHA-256
`SHA256SUMS.txt`: `f71f1c1c25b153eb85b71b7594fa832c7f5e21c0c5c1e915f67b191d10ac2242`.
На момент переноса RTOS-01 оставалась PARTIAL до независимого ревью;
исторический baseline не изменён.

## Переданный независимый аудит критерия RTOS-01

По переданному результату независимого `yi-verifier`: **eligible DONE**
для выбранной условной статической цепи по критерию плана, не для всего
boot/runtime. Проверены 6/6 хешей manifest, SHA-256 исходного
`boot-export-full.txt`
`54198612a2571204702583395417fb5882642709ef5bacc15fcd8f6e9c076125`,
443 instruction instances, 323 уникальных адреса, mismatch 0. По аудиту
guards и возвраты выбранного пути покрыты.

Критерий плана требует инструкции, адреса и условия выбранной цепи с
явными runtime/mapping границами; представленный ledger и переданный аудит
относятся именно к нему. Эффекты opaque calls и сохранность frame остаются
предпосылками; фактическое исполнение, выбор задачи и полная MMU не доказаны.
