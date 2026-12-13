#include "sd-observer.h"
#include <limits.h>

static bool fail(struct sd_observer *o, uint64_t live)
{
    o->failed = true;
    (void)drain_report(o->drain, o->rtos, live, o->boot, o->batch,
                       DRAIN_FAILED, NULL, NULL);
    return false;
}

bool sd_observer_begin(struct sd_observer *o, struct drain *d,
                       struct rtos_link *r, uint64_t live, uint64_t batch,
                       uint64_t media, uint64_t init)
{
    if (!o || !d || !r || !media || !init ||
        !drain_begin(d, r, live, batch))
        return false;
    *o = (struct sd_observer){
        .drain = d, .rtos = r, .boot = live, .batch = batch,
        .next = 1, .media = media, .init = init,
        .trace = { .boot = live, .batch = batch }
    };
    return true;
}

bool sd_observer_event(struct sd_observer *o, uint64_t live,
                       const struct sd_observer_event *e)
{
    if (!o || !o->drain || !o->rtos)
        return false;
    if (o->failed)
        return false;
    if (!e || live != o->boot || !live || e->boot != o->boot ||
        e->batch != o->batch || e->seq != o->next ||
        e->media != o->media || e->init != o->init || e->write != o->write ||
        o->next == UINT64_MAX || o->committed)
        return fail(o, live);
    ++o->next;
    switch (e->kind) {
    case OBS_WRITE_BEGIN:
        if (o->closed || o->writing || o->init_pending || !e->a ||
            UINT64_MAX - o->requested < e->a)
            return fail(o, live);
        o->writing = true;
        o->pending = e->a;
        o->requested += e->a;
        break;
    case OBS_ATTEMPT_ERROR:
        if (o->closed || !o->writing || o->init_pending)
            return fail(o, live);
        break;
    case OBS_INIT_START:
        if (o->closed || o->init_pending || o->init == UINT64_MAX)
            return fail(o, live);
        o->init_pending = true;
        ++o->init;
        break;
    case OBS_INIT_OK:
        if (o->closed || !o->init_pending)
            return fail(o, live);
        o->init_pending = false;
        break;
    case OBS_WRITE_OK:
        if (o->closed || !o->writing || o->init_pending ||
            e->a != o->pending || o->write == UINT64_MAX ||
            UINT64_MAX - o->completed < e->a)
            return fail(o, live);
        o->completed += e->a;
        ++o->write;
        o->writing = false;
        break;
    case OBS_CLOSE_BATCH:
        if (o->closed || o->writing || o->init_pending)
            return fail(o, live);
        o->closed = true;
        break;
    case OBS_LINUX_FENCED:
    case OBS_RTOS_FENCED: {
        bool linux_side = e->kind == OBS_LINUX_FENCED;
        if (!o->closed || (linux_side ? o->linux_fenced : o->rtos_fenced))
            return fail(o, live);
        (void)drain_report(o->drain, o->rtos, live, o->boot, o->batch,
                           linux_side ? LINUX_FENCED : RTOS_FENCED, NULL, NULL);
        if (linux_side)
            o->linux_fenced = true;
        else
            o->rtos_fenced = true;
        break;
    }
    case OBS_SYNC_OK:
        if (!o->linux_fenced || !o->rtos_fenced || o->synced || o->collecting)
            return fail(o, live);
        o->synced = true;
        break;
    case OBS_DIRTY_CLEAR:
        if (!o->synced || o->clean || o->collecting)
            return fail(o, live);
        o->clean = true;
        break;
    case OBS_SD_BEGIN:
        if (!o->clean || o->collecting)
            return fail(o, live);
        o->collecting = true;
        break;
    case OBS_SD_SAMPLE:
        if (!o->collecting || !e->evidence_id ||
            e->completion != OBS_COMPLETION_OK || e->a == SD_INVALID ||
            e->a > UINT32_MAX || e->b > UINT32_MAX ||
            o->trace.count == sizeof o->trace.samples / sizeof o->trace.samples[0])
            return fail(o, live);
        for (uint32_t i = 0; i < o->trace.count; ++i) {
            if (o->evidence_ids[i] == e->evidence_id &&
                !(e->a == SD_BUSY_END_MS && i + 1 == o->trace.count &&
                  o->trace.samples[i].kind == SD_WRITE261))
                return fail(o, live);
        }
        o->evidence_ids[o->trace.count] = e->evidence_id;
        o->trace.samples[o->trace.count++] =
            (struct sd_sample){ (uint32_t)e->a, (uint32_t)e->b };
        break;
    case OBS_WRITE_FAILED:
    case OBS_LOST:
    case OBS_MEDIA_CHANGED:
    case OBS_EXCLUSION_LOST:
    case OBS_SYNC_FAILED:
    case OBS_DIRTY_UNKNOWN:
    default:
        return fail(o, live);
    }
    return true;
}

enum action sd_observer_commit(struct sd_observer *o, uint64_t live,
                               struct frame *out)
{
    if (!o || !o->drain || !o->rtos || o->failed)
        return NONE;
    if (live != o->boot || !live || o->committed) {
        (void)fail(o, live);
        return NONE;
    }
    if (!o->closed || !o->linux_fenced || !o->rtos_fenced ||
        !o->synced || !o->clean || !o->collecting)
        return NONE;
    const struct flush_result proof = {
        .requested = o->requested, .completed = o->completed,
        .checks = ALL_FLUSH_CHECKS, .sd = &o->trace
    };
    o->committed = true;
    enum action result = drain_report(o->drain, o->rtos, live, o->boot,
                                      o->batch, FLUSH_DONE, &proof, out);
    if (o->drain->phase != DRAINED)
        o->failed = true;
    return result;
}
