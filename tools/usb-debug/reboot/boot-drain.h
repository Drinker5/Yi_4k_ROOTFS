/* Offline cold-start barrier. No transport, filesystem or device access. */
#ifndef YI_BOOT_DRAIN_H
#define YI_BOOT_DRAIN_H

#include "boot-link.h"

enum drain_report { LINUX_FENCED, RTOS_FENCED, FLUSH_DONE, DRAIN_FAILED };
enum drain_phase { DRAIN_IDLE, FENCING, FLUSH_PENDING, DRAINED, DRAIN_BLOCKED };
/* Positive evidence for the entire closed batch, not flags from a slot walk.
 * WRITES_CHECKED requires individual results and exact counts for EVERY write;
 * a matching total cannot substitute for this. A known empty batch is valid. */
enum flush_check {
    SYNC_CHECKED = 1u, WRITES_CHECKED = 2u, NO_DIRTY_DATA = 4u,
    ALL_FLUSH_CHECKS = SYNC_CHECKED | WRITES_CHECKED | NO_DIRTY_DATA
};
/* Ordered observations from one selected native SD card after the last write.
 * Register reads are bytes from successful, validated responses; SD_STATUS
 * byte 22 is in wire order. Do not drop failed commands, removals, resets,
 * lost samples or subsequent writes: emit SD_INVALID and stop collecting.
 * This is a bounded offline trace, not a driver or a command interface. */
enum sd_observation {
    SD_INVALID, SD_CMD13_R1, SD_STATUS_BYTE22, SD_PERF4, SD_PERF260,
    SD_WRITE261, SD_BUSY_END_MS, SD_READ261
};
struct sd_sample { uint32_t kind, value; };
struct sd_trace {
    uint64_t boot, batch;
    uint32_t count;
    struct sd_sample samples[16];
};
struct flush_result {
    uint64_t requested, completed;
    uint32_t sync_error, write_error, checks;
    const struct sd_trace *sd;
};
struct drain {
    uint64_t boot, batch, blocks;
    enum drain_phase phase;
    bool linux_fenced, rtos_fenced;
    struct sd_trace accepted;
};

/*
 * Serialize with all RTOS decisions. One close per boot, after selection or
 * cancellation. A fence covers all outstanding work and stays closed until
 * ownership is settled. Reports carry the ORIGINAL non-reused (boot,batch).
 * Issue one lower-level flush on entry into FLUSH_PENDING, never earlier.
 * Supply a final result only for FLUSH_DONE. Latch any error across the
 * batch. Unknown media/cache state is not success; use DRAIN_FAILED on loss
 * of exclusion or uncertainty. This model does not obtain hardware evidence.
 */
bool drain_begin(struct drain *d, struct rtos_link *r, uint64_t live, uint64_t batch);
enum action drain_report(struct drain *d, struct rtos_link *r, uint64_t live,
                         uint64_t origin, uint64_t batch, enum drain_report report,
                         const struct flush_result *flush, struct frame *out);

#endif
