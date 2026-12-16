Independent rerun: PASS, exit 0.
RTOS SHA256: 523634af1198d5929cd7e5542fde6e5e95c16016d26789c72fd21ff56acae4c7.
Phases (8): reset-built-tables, application-pool-creation-arguments-only, ambalink-config-initializer, dynamic-linux-window, actual-fdt-bootargs-and-memory-fixups, late-high-vector-aliases, dispatch-and-context-initialization, vector-L1-L2-and-dispatch-restore.
Final FDT Linux memory: 0x3ca00000..0x40000000; ppm2: 0x100000..0x3c000000. Bootargs: root=/dev/mtdblock5 rootfstype=squashfs console=ttyS2 nr_cpus=1 maxcpus=0
Pool function arguments only: [{"control":"0xa0fd7114","start":"0xc1100000","size":"0x1af00000"},{"control":"0xa0fe7220","start":"0xa2100000","size":"0x1000000"}]
Overlapping writes: 0; negative controls rejected: XN, physical-page.
Coverage limit: execution uses Unicorn with MMU disabled; it covers the selected path, not all firmware writers or physical hardware. Pool memory is not initialized/allocated, only arguments checked. Restore uses synthetic saved context.
