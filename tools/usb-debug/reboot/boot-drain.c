#include "boot-drain.h"

/* Accept only a clean TRAN + READY_FOR_DATA. Never discard an earlier
 * error (some R1 bits clear on read) or treat an ACMD13 as CMD13. */
static bool ready(const struct sd_trace *t, unsigned *i)
{
    while (*i < t->count && t->samples[*i].kind == SD_CMD13_R1) {
        uint32_t r1 = t->samples[(*i)++].value;
        if (r1 == 0x900)
            return true;
        if (r1 != 0xe00 && r1 != 0xf00 && r1 != 0x800)
            return false;
    }
    return false;
}

static bool sd_complete(const struct drain *d, const struct sd_trace *t)
{
    unsigned i = 0;
    if (!t || t->boot != d->boot || t->batch != d->batch ||
        t->count > sizeof t->samples / sizeof t->samples[0] || !ready(t, &i))
        return false;
    /* SD Physical Layer 9.10 §§4.17, 5.8.2.2. Require consistent support
     * indications. Merely finding Cache Enable clear cannot exclude earlier
     * cached writes on a card which supports caching. */
    const struct sd_sample *s = &t->samples[i];
    if (t->count - i < 3 || s[0].kind != SD_STATUS_BYTE22 || s[0].value > 255 ||
        s[1].kind != SD_PERF4 || s[2].kind != SD_PERF260)
        return false;
    bool cached = (s[0].value & 4u) != 0; /* SD_STATUS[330] */
    if (s[1].value != (unsigned)cached || s[2].value != (unsigned)cached)
        return false;
    i += 3;
    if (cached) {
        s = &t->samples[i];
        if (t->count - i < 3 || s[0].kind != SD_WRITE261 || s[0].value != 1 ||
            s[1].kind != SD_BUSY_END_MS || s[1].value > 1000 ||
            s[2].kind != SD_READ261 || s[2].value != 0)
            return false;
        i += 3;
    }
    if (!ready(t, &i) || i != t->count)
        return false;
    /* A retry must reproduce the one accepted observation, not a second
     * plausible flush. Ignore unused capacity and struct padding. */
    if (d->phase == DRAINED) {
        if (d->accepted.count != t->count)
            return false;
        for (i = 0; i < t->count; ++i)
            if (d->accepted.samples[i].kind != t->samples[i].kind ||
                d->accepted.samples[i].value != t->samples[i].value)
                return false;
    }
    return true;
}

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
                         const struct flush_result *flush, struct frame *out)
{
    if (!arbiter_current(&r->choice, live) || d->boot != live ||
        origin != live || batch != d->batch || d->phase == DRAIN_BLOCKED)
        return NONE;
    if (report == FLUSH_DONE) {
        /* Discard premature responses. A contradictory final response after
         * DRAINED must still stop an as-yet uncommitted decision. */
        if (d->phase != FLUSH_PENDING && d->phase != DRAINED)
            return NONE;
        if (!flush || flush->checks != ALL_FLUSH_CHECKS ||
            flush->sync_error || flush->write_error ||
            flush->requested != flush->completed ||
            (d->phase == DRAINED && flush->requested != d->blocks) ||
            !sd_complete(d, flush->sd))
            report = DRAIN_FAILED;
    }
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
        d->blocks = flush->requested;
        d->accepted = *flush->sd;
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
