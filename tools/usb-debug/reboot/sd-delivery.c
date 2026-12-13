#include "sd-delivery.h"

/* All state and the observer/arbiter are protected by mu. */
static void fail_locked(struct sd_delivery *d)
{
    d->failed = true;
    (void)drain_report(d->drain, d->rtos, d->boot, d->boot, d->batch,
                       DRAIN_FAILED, NULL, NULL);
}

bool sd_delivery_init(struct sd_delivery *d, struct drain *drain,
                      struct rtos_link *rtos, uint64_t boot, uint64_t batch,
                      uint64_t media, uint64_t init)
{
    if (!d || !drain || !rtos || !boot || !batch || !media || !init)
        return false;
    *d = (struct sd_delivery){ .drain = drain, .rtos = rtos, .boot = boot,
        .batch = batch, .media = media, .init = init };
    if (pthread_mutex_init(&d->mu, NULL))
        return false;
    if (!sd_observer_begin(&d->observer, drain, rtos, boot, batch, media, init)) {
        (void)pthread_mutex_destroy(&d->mu);
        return false;
    }
    return true;
}

void sd_delivery_destroy(struct sd_delivery *d)
{
    (void)pthread_mutex_destroy(&d->mu);
}

enum sd_delivery_status sd_delivery_enter(struct sd_delivery *d,
    struct sd_delivery_producer *producer, struct sd_observer_event *e)
{
    (void)pthread_mutex_lock(&d->mu);
    enum sd_delivery_status result = DELIVERY_OK;
    if (d->failed) result = DELIVERY_FAIL;
    else if (!e || !producer || d->closed ||
             d->producer_count == SD_DELIVERY_CAP || d->producer_next == UINT64_MAX) {
        fail_locked(d);
        result = DELIVERY_FAIL;
    } else {
        unsigned slot = 0;
        while (d->producers[slot]) ++slot;
        *producer = (struct sd_delivery_producer){ slot, ++d->producer_next };
        d->producers[slot] = producer->id;
        ++d->producer_count;
        *e = (struct sd_observer_event){ .boot = d->boot, .batch = d->batch,
            .media = d->media, .init = d->init, .write = d->write };
    }
    (void)pthread_mutex_unlock(&d->mu);
    return result;
}

static bool producer_valid(const struct sd_delivery *d,
                           const struct sd_delivery_producer *p)
{
    return p && p->slot < SD_DELIVERY_CAP && p->id && d->producers[p->slot] == p->id;
}

enum sd_delivery_status sd_delivery_leave(struct sd_delivery *d,
    const struct sd_delivery_producer *p)
{
    (void)pthread_mutex_lock(&d->mu);
    enum sd_delivery_status result = DELIVERY_OK;
    if (d->failed) result = DELIVERY_FAIL;
    else if (!producer_valid(d, p)) {
        fail_locked(d);
        result = DELIVERY_FAIL;
    } else {
        for (unsigned i = 0; i < SD_DELIVERY_CAP; ++i) {
            if (d->reservations[i].seq && d->reservation_owner[i] == p->id) {
                fail_locked(d);
                result = DELIVERY_FAIL;
                break;
            }
        }
        if (result == DELIVERY_OK) {
            d->producers[p->slot] = 0;
            --d->producer_count;
        }
    }
    (void)pthread_mutex_unlock(&d->mu);
    return result;
}

enum sd_delivery_status sd_delivery_reserve(struct sd_delivery *d,
    const struct sd_delivery_producer *producer,
    const struct sd_observer_event *e, struct sd_delivery_ticket *ticket)
{
    (void)pthread_mutex_lock(&d->mu);
    if (d->failed) {
        (void)pthread_mutex_unlock(&d->mu);
        return DELIVERY_FAIL;
    }
    if (!e || !ticket || !producer_valid(d, producer) || d->committed ||
        e->boot != d->boot || e->batch != d->batch || e->media != d->media ||
        e->init != d->init || e->write != d->write ||
        d->last >= UINT64_MAX - 1 || d->active == SD_DELIVERY_CAP ||
        d->journal[(d->last + 1) % SD_DELIVERY_JOURNAL_CAP].seq ||
        (e->kind == OBS_INIT_START && d->init == UINT64_MAX) ||
        (e->kind == OBS_WRITE_OK && d->write == UINT64_MAX)) {
        fail_locked(d);
        (void)pthread_mutex_unlock(&d->mu);
        return DELIVERY_FAIL;
    }
    unsigned slot = 0;
    while (d->reservations[slot].seq)
        ++slot;
    *ticket = (struct sd_delivery_ticket){ .slot = slot, .seq = ++d->last };
    d->reservations[slot] = *e;
    d->reservations[slot].seq = ticket->seq;
    d->reservation_owner[slot] = producer->id;
    d->journal[ticket->seq % SD_DELIVERY_JOURNAL_CAP] = d->reservations[slot];
    d->taken[ticket->seq % SD_DELIVERY_JOURNAL_CAP] = false;
    if (e->kind == OBS_INIT_START)
        ++d->init;
    if (e->kind == OBS_WRITE_OK)
        ++d->write;
    ++d->active;
    (void)pthread_mutex_unlock(&d->mu);
    return DELIVERY_OK;
}

enum sd_delivery_status sd_delivery_publish(struct sd_delivery *d,
                                             const struct sd_delivery_ticket *t)
{
    (void)pthread_mutex_lock(&d->mu);
    if (d->failed) {
        (void)pthread_mutex_unlock(&d->mu);
        return DELIVERY_FAIL;
    }
    if (!t || t->slot >= SD_DELIVERY_CAP || !t->seq ||
        d->reservations[t->slot].seq != t->seq ||
        d->count == SD_DELIVERY_CAP) {
        fail_locked(d);
        (void)pthread_mutex_unlock(&d->mu);
        return DELIVERY_FAIL;
    }
    d->queue[(d->head + d->count) % SD_DELIVERY_CAP] = d->reservations[t->slot];
    ++d->count;
    d->reservations[t->slot].seq = 0;
    d->reservation_owner[t->slot] = 0;
    --d->active;
    (void)pthread_mutex_unlock(&d->mu);
    return DELIVERY_OK;
}

enum sd_delivery_status sd_delivery_close(struct sd_delivery *d)
{
    (void)pthread_mutex_lock(&d->mu);
    enum sd_delivery_status result = DELIVERY_OK;
    if (d->failed || d->closed) {
        if (!d->failed) fail_locked(d);
        result = DELIVERY_FAIL;
    } else {
        d->closed = true;
    }
    (void)pthread_mutex_unlock(&d->mu);
    return result;
}

enum sd_delivery_status sd_delivery_seal(struct sd_delivery *d,
                                         struct sd_delivery_mark *mark)
{
    (void)pthread_mutex_lock(&d->mu);
    enum sd_delivery_status result = DELIVERY_OK;
    if (d->failed) result = DELIVERY_FAIL;
    else if (!d->closed || d->sealed || !mark) {
        fail_locked(d);
        result = DELIVERY_FAIL;
    } else if (d->active || d->producer_count) result = DELIVERY_WAIT;
    else {
        d->mark = (struct sd_delivery_mark){d->boot, d->batch, d->media,
                                            d->init, d->write, d->last};
        d->sealed = true;
        *mark = d->mark;
    }
    (void)pthread_mutex_unlock(&d->mu);
    return result;
}

static bool same_mark(const struct sd_delivery_mark *a,
                      const struct sd_delivery_mark *b)
{
    return a->boot == b->boot && a->batch == b->batch && a->media == b->media &&
           a->init == b->init && a->write == b->write && a->last == b->last;
}

enum sd_delivery_status sd_delivery_accept_mark(struct sd_delivery *d,
    const struct sd_delivery_mark *mark)
{
    (void)pthread_mutex_lock(&d->mu);
    enum sd_delivery_status result = DELIVERY_OK;
    if (d->failed) result = DELIVERY_FAIL;
    else if (!d->sealed || d->mark_received || !mark || !same_mark(mark, &d->mark)) {
        fail_locked(d);
        result = DELIVERY_FAIL;
    } else d->mark_received = true;
    (void)pthread_mutex_unlock(&d->mu);
    return result;
}

enum sd_delivery_status sd_delivery_take(struct sd_delivery *d,
                                        struct sd_observer_event *e)
{
    (void)pthread_mutex_lock(&d->mu);
    enum sd_delivery_status result = DELIVERY_OK;
    if (d->failed) result = DELIVERY_FAIL;
    else if (!e) { fail_locked(d); result = DELIVERY_FAIL; }
    else if (!d->count) result = DELIVERY_WAIT;
    else {
        *e = d->queue[d->head];
        unsigned slot = (unsigned)(e->seq % SD_DELIVERY_JOURNAL_CAP);
        if (d->journal[slot].seq != e->seq || d->taken[slot]) {
            fail_locked(d);
            (void)pthread_mutex_unlock(&d->mu);
            return DELIVERY_FAIL;
        }
        d->taken[slot] = true;
        d->head = (d->head + 1) % SD_DELIVERY_CAP;
        --d->count;
    }
    (void)pthread_mutex_unlock(&d->mu);
    return result;
}

static bool same_event(const struct sd_observer_event *a,
                       const struct sd_observer_event *b)
{
    return a->boot == b->boot && a->batch == b->batch && a->seq == b->seq &&
           a->media == b->media && a->init == b->init && a->write == b->write &&
           a->kind == b->kind && a->a == b->a && a->b == b->b &&
           a->evidence_id == b->evidence_id && a->completion == b->completion;
}

enum sd_delivery_status sd_delivery_observe(struct sd_delivery *d,
    const struct sd_observer_event *e)
{
    (void)pthread_mutex_lock(&d->mu);
    enum sd_delivery_status result = DELIVERY_OK;
    if (d->failed) result = DELIVERY_FAIL;
    else if (!e || !e->seq || e->seq > d->last ||
             !d->taken[e->seq % SD_DELIVERY_JOURNAL_CAP] ||
             !same_event(e, &d->journal[e->seq % SD_DELIVERY_JOURNAL_CAP]) ||
             !sd_observer_event(&d->observer, d->boot, e)) {
        fail_locked(d);
        result = DELIVERY_FAIL;
    } else {
        unsigned slot = (unsigned)(e->seq % SD_DELIVERY_JOURNAL_CAP);
        d->journal[slot].seq = 0;
        d->taken[slot] = false;
    }
    (void)pthread_mutex_unlock(&d->mu);
    return result;
}

enum sd_delivery_status sd_delivery_commit(struct sd_delivery *d,
                                            struct frame *out, enum action *action)
{
    (void)pthread_mutex_lock(&d->mu);
    enum sd_delivery_status result = DELIVERY_WAIT;
    if (action)
        *action = NONE;
    if (d->failed) result = DELIVERY_FAIL;
    else if (!action || d->committed) {
        fail_locked(d);
        result = DELIVERY_FAIL;
    } else if (d->sealed && d->mark_received && d->closed &&
               !d->active && !d->producer_count) {
        struct sd_observer *o = &d->observer;
        if (o->next - 1 > d->mark.last) {
            fail_locked(d);
            result = DELIVERY_FAIL;
        } else if (o->next - 1 == d->mark.last) {
            if (o->boot != d->mark.boot || o->batch != d->mark.batch ||
                o->media != d->mark.media || o->init != d->mark.init ||
                o->write != d->mark.write) {
                fail_locked(d);
                result = DELIVERY_FAIL;
            } else {
                *action = sd_observer_commit(o, d->boot, out);
                if (o->failed) {
                    fail_locked(d);
                    result = DELIVERY_FAIL;
                } else if (o->committed) {
                    d->committed = true;
                    result = DELIVERY_OK;
                }
            }
        }
    }
    (void)pthread_mutex_unlock(&d->mu);
    return result;
}

void sd_delivery_fault(struct sd_delivery *d)
{
    (void)pthread_mutex_lock(&d->mu);
    fail_locked(d);
    (void)pthread_mutex_unlock(&d->mu);
}

void sd_delivery_expire(struct sd_delivery *d)
{
    sd_delivery_fault(d);
}
