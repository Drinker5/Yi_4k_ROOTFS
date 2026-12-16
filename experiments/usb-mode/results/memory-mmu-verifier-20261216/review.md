Corrected run exit 0. RTOS=523634af1198d5929cd7e5542fde6e5e95c16016d26789c72fd21ff56acae4c7.
Primary wait SCTLR=0xc50078, secondary=0xc50078.
MMU enabled SCTLR=0xc5787d, TTBR0=0xa0b9c000, DACR=0x1; FIFO=four groups passed with MMU enabled.
Patch page control count=3; CP15 context roundtrips=2.
Raw diagnostic run exit 1, effective SCTLR remained 0x7805, exception at 0xa04a1f64.
Limit: one Cortex-A9 SCTLR write is corrected per cited RAO bits; CPU1 sequential and board wakeup stubbed, caches/coherence and complete scheduler omitted; alternate TTBR is fixture, not device/provider context.

