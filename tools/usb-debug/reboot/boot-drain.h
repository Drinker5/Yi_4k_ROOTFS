/* Offline cold-start barrier. No transport, filesystem or device access. */
#ifndef YI_BOOT_DRAIN_H
#define YI_BOOT_DRAIN_H

#include "boot-link.h"

enum drain_report { LINUX_FENCED, RTOS_FENCED, FLUSH_DONE, DRAIN_FAILED };
enum drain_phase { DRAIN_IDLE, FENCING, FLUSH_PENDING, DRAINED, DRAIN_BLOCKED };
struct drain {
    uint64_t boot, batch;
    enum drain_phase phase;
    bool linux_fenced, rtos_fenced;
};

/*
 * Serialize with all RTOS decisions. One close per boot, after selection or
 * cancellation. A fence covers all outstanding work and stays closed until
 * ownership is settled. Reports carry the ORIGINAL non-reused (boot,batch).
 * Issue one lower-level flush on entry into FLUSH_PENDING, never earlier.
 * A failed or uncertain fence/flush must not be reported as completion.
 */
bool drain_begin(struct drain *d, struct rtos_link *r, uint64_t live, uint64_t batch);
enum action drain_report(struct drain *d, struct rtos_link *r, uint64_t live,
                         uint64_t origin, uint64_t batch, enum drain_report report,
                         struct frame *out);

#endif
