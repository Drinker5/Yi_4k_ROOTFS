#include "boot-drain.h"

bool drain_begin(struct drain *d, struct rtos_link *r, uint64_t live, uint64_t batch)
{
    struct arbiter *a = &r->choice;
    if (!arbiter_current(a, live) || !batch || d->phase != DRAIN_IDLE ||
        a->owner != UNDECIDED || a->released || !(a->requested || a->fallback))
        return false;
    *d = (struct drain){ .boot = live, .batch = batch, .phase = FENCING };
    return true;
}

enum action drain_report(struct drain *d, struct rtos_link *r, uint64_t live,
                         uint64_t origin, uint64_t batch, enum drain_report report,
                         struct frame *out)
{
    if (!arbiter_current(&r->choice, live) || d->boot != live ||
        origin != live || batch != d->batch || d->phase == DRAIN_BLOCKED)
        return NONE;
    switch (report) {
    case LINUX_FENCED:
        if (d->phase != FENCING)
            return NONE;
        d->linux_fenced = true;
        break;
    case RTOS_FENCED:
        if (d->phase != FENCING)
            return NONE;
        d->rtos_fenced = true;
        break;
    case FLUSH_DONE:
        if (d->phase != FLUSH_PENDING)
            return NONE;
        d->phase = DRAINED;
        return rtos_local(r, live, origin, RELEASED, out);
    case DRAIN_FAILED:
    default:
        /* Lost exclusion even after the flush: stop READY and timeout too.
         * No local action can recall a grant that was already published. */
        d->phase = DRAIN_BLOCKED;
        arbiter_current(&r->choice, 0);
        return NONE;
    }
    if (d->linux_fenced && d->rtos_fenced)
        d->phase = FLUSH_PENDING;
    return NONE;
}
