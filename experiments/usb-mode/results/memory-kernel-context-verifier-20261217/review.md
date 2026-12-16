# Combined Linux context verifier

Command run once with the requested RTOS and Linux kernel artifacts. Raw streams and status are preserved in `stdout.log`, `stderr.log`, and `exit-code.txt`.

- Exit code: 0; stderr is empty.
- RTOS SHA-256: `523634af1198d5929cd7e5542fde6e5e95c16016d26789c72fd21ff56acae4c7`.
- Linux kernel SHA-256: `d2a56ebe33f42866466b37b4a8ac29cf79a5c60c035ea776c431567ddeec1f7f`.
- Verifier source SHA-256 at audit: `3bb238a8c3c53a67dbe3fde0b41710b0cc4ca7c8426ee7679e9ab3488791235c`.

The run entered the actual Linux CPU save window `0x400198D0..0x400198FC` and resume window `0x40019900..0x40019960` while RTOS MMU was active. Linux saved TTBCR=0 and TTBR1=0. The negative control changed TTBCR to N=1 and TTBR1 to the alternate L1 table; the high-page canary returned `0x5A`, confirming the changed selector affected translation. Linux resume restored TTBCR=0 and saved TTBR1=0, and the original high-page fetch returned 7. The actual RTOS return restored its complete expected CP15 state and the fetch remained 7.

Coverage is limited to these real CPU register save/resume windows and their surrounding modeled path. It does not execute a full Linux boot, scheduler-driven suspend/resume, or platform power operations. MMU translation and memory are provided by Unicorn fixtures; this is not hardware or camera proof.
