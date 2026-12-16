# Final MMU runtime verifier: pools

Independent final run: `final-pools-run.log`; exit code in `final-pools-exit-code.txt`.

- Exit code: 0.
- RTOS input SHA-256: `523634af1198d5929cd7e5542fde6e5e95c16016d26789c72fd21ff56acae4c7` (the script checks this exact input).
- Verifier source SHA-256 at audit: `262962fad83a8ff703641088fc010c717d053a46c1d816673af44b52ff5e01c1`.
- Boot state records `TTBCR=0`, `TTBR1=0`; the source asserts TTBCR.N is zero. CPU0 and sequential CPU1 boot setup agree on CP15 state, and four FIFO groups run with MMU enabled.
- The new pool phase runs the real `A018756C..A0187670` path, including two calls through `A03BC6B0..A03C3524`. Both resulting controls carry signature `0x42595445`; pool 1 registers start `0xC1100000`, size `0x1AF00000`, free `0x1AEFFFF8`; pool 2 registers start `0xA2100000`, size `0x01000000`, free `0x00FFFFF8`. The fixture maps only sparse first/last backing pages for the distant physical ranges; this validates code execution and pool headers/arguments under the emulator's prepared translation regime, not physical DRAM behavior.
- Actual backup creator/restore remains covered: backup `0xDC450000`, metadata `0xDC440000`, 24,608 bytes restored, four changed targets recovered. Event-success is stubbed and execution stops before hardware persistence.
- Three page fetch controls, two CP15 context roundtrips with alternate TTBR0, preserved patch data and six code spans pass.

Bounds: the run executes the exact RTOS boot MMU activation, FIFO paths, pool creation, and selected backup/restore code under Unicorn. It does not establish hardware admission or complete goal closure. MMIO is a zeroed fixture; one hardware wakeup and event success are stubbed; CPU1 table setup is sequential. It is not proof of cache coherence, DSP/full scheduler behavior, actual DRAM allocation, or camera/device persistence.
