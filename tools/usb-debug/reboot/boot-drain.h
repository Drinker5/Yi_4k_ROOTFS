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
    MEDIA_READY = 8u, CACHE_SAFE = 16u,
    ALL_FLUSH_CHECKS = SYNC_CHECKED | WRITES_CHECKED | NO_DIRTY_DATA |
                       MEDIA_READY | CACHE_SAFE
};
struct flush_result {
    uint64_t requested, completed;
    uint32_t sync_error, write_error, checks;
};
struct drain {
    uint64_t boot, batch, blocks;
    enum drain_phase phase;
    bool linux_fenced, rtos_fenced;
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
