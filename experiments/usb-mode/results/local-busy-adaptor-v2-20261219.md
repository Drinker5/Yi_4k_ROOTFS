# Local busy adaptor v2 - offline

Run Z:\opencode\yi-fifo-check-venv\Scripts\python.exe -B experiments/usb-mode/results/local-busy-adaptor-v2-20261219.py. Trace is local-busy-adaptor-v2-20261219.trace.txt. Exact experimental input SHA 523634af1198d5929cd7e5542fde6e5e95c16016d26789c72fd21ff56acae4c7 verified. A32 LE; runtime mapping used is a0100000 plus raw offset.

P2 corrected: after atomic lock and PUSH {r4,lr}, MOVW/MOVT lr loads original a03d4c1c, followed by B a03d4c40, not BL from scratch. Helper exits use original lock release, barrier and POP. The shared wrapper remains byte-identical. Only code site changed in Unicorn is raw 2d4edc, original bytes dd25f9eb; scratch a2002000 exists only in emulated RAM. No firmware raw written.

Original vs prototype: at a03d4ee0 and a0128560, r0-r12 SP LR CPSR match for success, injected late helper failure and early rejection with [a13c8224]=a1801000 and [a1801000]=0. Busy has identical registers at a0128560; guard intentionally differs. These are fixture-level comparisons, not complete memory or interrupt equivalence.

Busy returns -1, no guard write, no create; after modeled release retry reaches create. STREX: host memory write changes lock from 0 to 76543210 after real LDREX and before actual emulated STREX, which executes and returns r3=1; lock retains 76543210, no poison/create, and modeled release permits retry. Unicorn exclusives are not hardware scheduling. Early and late reject write fatal guard and block retry. Late delete result is an a045c19c stub.

For yi-build placement: exactly 0x6c bytes (27 A32 words), start 4-byte aligned, busy entry offset +0x50 including NOP fill. At virtual destination C relocate callsite a03d4edc -> C (BL); conditional branches C+0x10 and C+0x20 -> C+0x50; B C+0x34 -> a03d4c40; B C+0x68 -> a0128560. Every B/BL uses signed 24-bit word displacement relative to PC+8, range -0x2000000..+0x1fffffc, with 4-byte alignment. LR literal a03d4c1c remains exact, not relocated with cave. Verify callsite bytes, helper/wrapper unchanged, candidate cave capacity, lifetime and instruction-cache synchronization. Recalculate branches from emitted bytes; no universal raw-to-runtime mapping asserted.

No deployment, boot, device state or complete equivalence proof; independent test/review and marked build remain required.
