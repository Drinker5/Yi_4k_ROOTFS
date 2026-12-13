/* Deterministic host-only pthread/queue tests. No camera, device or network. */
#include "sd-delivery.h"
#undef NDEBUG
#include <assert.h>
#include <stdatomic.h>
#include <stdio.h>

#define BOOT UINT64_C(0x200000007)
#define BATCH UINT64_C(0x300000002)

struct fixture {
    struct rtos_link r;
    struct drain drain;
    struct sd_delivery delivery;
    struct frame out;
};

static void setup(struct fixture *f)
{
    *f = (struct fixture){ .r = { .choice = { .boot = BOOT } } };
    assert(rtos_local(&f->r, BOOT, BOOT, USE_FILES, &f->out) == NONE);
    assert(sd_delivery_init(&f->delivery, &f->drain, &f->r, BOOT, BATCH, 11, 12));
}

static void cleanup(struct fixture *f)
{
    sd_delivery_destroy(&f->delivery);
}

struct producer {
    struct sd_delivery *d;
    enum sd_observer_kind kind;
    uint64_t a, b;
    enum sd_delivery_status result;
};
static _Atomic uint64_t evidence_counter = 1;

static void *produce(void *arg)
{
    struct producer *p = arg;
    struct sd_observer_event e;
    struct sd_delivery_ticket t;
    struct sd_delivery_producer owner;
    p->result = sd_delivery_enter(p->d, &owner, &e);
    if (p->result != DELIVERY_OK) return NULL;
    e.kind = p->kind;
    e.a = p->a;
    e.b = p->b;
    if (e.kind == OBS_SD_SAMPLE) {
        /* Source-controlled unique operation ID; synthetic completion. */
        e.evidence_id = atomic_fetch_add(&evidence_counter, 1);
        e.completion = OBS_COMPLETION_OK;
    }
    p->result = sd_delivery_reserve(p->d, &owner, &e, &t);
    if (p->result == DELIVERY_OK)
        p->result = sd_delivery_publish(p->d, &t);
    if (p->result == DELIVERY_OK)
        p->result = sd_delivery_leave(p->d, &owner);
    return NULL;
}

static void enqueue(struct fixture *f, enum sd_observer_kind kind,
                    uint64_t a, uint64_t b)
{
    struct producer p = { .d = &f->delivery, .kind = kind, .a = a, .b = b };
    pthread_t thread;
    assert(!pthread_create(&thread, NULL, produce, &p));
    assert(!pthread_join(thread, NULL));
    assert(p.result == DELIVERY_OK);
}

static struct sd_observer_event take(struct fixture *f)
{
    struct sd_observer_event e;
    assert(sd_delivery_take(&f->delivery, &e) == DELIVERY_OK);
    return e;
}

static void deliver(struct fixture *f, struct sd_observer_event *e)
{
    assert(sd_delivery_observe(&f->delivery, e) == DELIVERY_OK);
}

static void emit(struct fixture *f, enum sd_observer_kind kind,
                 uint64_t a, uint64_t b)
{
    enqueue(f, kind, a, b);
    struct sd_observer_event e = take(f);
    deliver(f, &e);
}

/* A complete uncached trace. Four samples leave only the final CMD13. */
static void prefix(struct fixture *f, unsigned samples)
{
    const struct sd_sample s[] = {
        {SD_CMD13_R1, 0x900}, {SD_STATUS_BYTE22, 0},
        {SD_PERF4, 0}, {SD_PERF260, 0}, {SD_CMD13_R1, 0x900}
    };
    emit(f, OBS_CLOSE_BATCH, 0, 0); /* explicitly known empty write set */
    emit(f, OBS_LINUX_FENCED, 0, 0);
    emit(f, OBS_RTOS_FENCED, 0, 0);
    emit(f, OBS_SYNC_OK, 0, 0);
    emit(f, OBS_DIRTY_CLEAR, 0, 0);
    emit(f, OBS_SD_BEGIN, 0, 0);
    assert(samples <= 5);
    for (unsigned i = 0; i < samples; ++i)
        emit(f, OBS_SD_SAMPLE, s[i].kind, s[i].value);
}

static struct sd_delivery_mark seal(struct fixture *f)
{
    struct sd_delivery_mark mark;
    assert(sd_delivery_close(&f->delivery) == DELIVERY_OK);
    assert(sd_delivery_seal(&f->delivery, &mark) == DELIVERY_OK);
    return mark;
}

static enum sd_delivery_status commit(struct fixture *f, enum action *a)
{
    return sd_delivery_commit(&f->delivery, &f->out, a);
}

static void blocked(struct fixture *f)
{
    enum action a;
    assert(commit(f, &a) == DELIVERY_FAIL);
    assert(a == NONE && f->drain.phase == DRAIN_BLOCKED &&
           f->r.choice.owner == UNDECIDED);
}

static void critical_lost_change(void)
{
    struct fixture f;
    struct sd_delivery_mark mark;
    struct sd_observer_event last;
    enum action a;
    /* Paired unsafe bypass: the earlier prefix by itself would start Files,
     * even though a registered card-change event has gone missing. */
    setup(&f);
    prefix(&f, 5);
    enqueue(&f, OBS_MEDIA_CHANGED, 0, 0);
    last = take(&f);
    assert(last.kind == OBS_MEDIA_CHANGED);
    assert(sd_observer_commit(&f.delivery.observer, BOOT, &f.out) == START_FILES);
    cleanup(&f);

    /* The delivery wrapper must not repeat this unsafe bypass. */
    setup(&f);
    prefix(&f, 5);
    enqueue(&f, OBS_MEDIA_CHANGED, 0, 0);
    last = take(&f); /* injected loss: never deliver last */
    (void)last;
    mark = seal(&f);
    assert(sd_delivery_accept_mark(&f.delivery, &mark) == DELIVERY_OK);
    assert(f.delivery.observer.next - 1 + 1 == mark.last);
    assert(commit(&f, &a) == DELIVERY_WAIT && a == NONE);
    sd_delivery_expire(&f.delivery);
    blocked(&f);
    cleanup(&f);
}

static void success_and_tail(void)
{
    struct fixture f;
    struct sd_delivery_mark mark;
    struct sd_observer_event last;
    enum action a;
    setup(&f);
    prefix(&f, 4);
    enqueue(&f, OBS_SD_SAMPLE, SD_CMD13_R1, 0x900);
    last = take(&f); /* queue is empty but final observation is in transit */
    mark = seal(&f);
    assert(sd_delivery_accept_mark(&f.delivery, &mark) == DELIVERY_OK);
    assert(commit(&f, &a) == DELIVERY_WAIT && a == NONE);
    deliver(&f, &last);
    assert(commit(&f, &a) == DELIVERY_OK && a == START_FILES);
    assert(f.drain.blocks == 0);
    cleanup(&f);
    setup(&f);
    prefix(&f, 5);
    mark = seal(&f);
    assert(commit(&f, &a) == DELIVERY_WAIT && a == NONE); /* delayed mark */
    assert(sd_delivery_accept_mark(&f.delivery, &mark) == DELIVERY_OK);
    assert(commit(&f, &a) == DELIVERY_OK && a == START_FILES);
    cleanup(&f);

    setup(&f);
    prefix(&f, 5);
    (void)seal(&f); /* mark lost */
    assert(commit(&f, &a) == DELIVERY_WAIT && a == NONE);
    sd_delivery_expire(&f.delivery);
    blocked(&f);
    cleanup(&f);
}

struct held {
    struct sd_delivery *d;
    pthread_mutex_t mu;
    pthread_cond_t cv;
    bool reserved, release, before_reserve;
    enum sd_delivery_status result;
};

static void *hold_publisher(void *arg)
{
    struct held *h = arg;
    struct sd_observer_event e;
    struct sd_delivery_ticket ticket;
    struct sd_delivery_producer owner;
    assert(sd_delivery_enter(h->d, &owner, &e) == DELIVERY_OK);
    e.kind = OBS_SD_SAMPLE;
    e.a = SD_CMD13_R1;
    e.b = 0x900;
    e.evidence_id = UINT64_C(987654321);
    e.completion = OBS_COMPLETION_OK;
    if (!h->before_reserve)
        assert(sd_delivery_reserve(h->d, &owner, &e, &ticket) == DELIVERY_OK);
    assert(!pthread_mutex_lock(&h->mu));
    h->reserved = true;
    assert(!pthread_cond_signal(&h->cv));
    while (!h->release)
        assert(!pthread_cond_wait(&h->cv, &h->mu));
    assert(!pthread_mutex_unlock(&h->mu));
    h->result = h->before_reserve ?
        sd_delivery_reserve(h->d, &owner, &e, &ticket) : DELIVERY_OK;
    if (h->result == DELIVERY_OK)
        h->result = sd_delivery_publish(h->d, &ticket);
    if (h->result == DELIVERY_OK)
        h->result = sd_delivery_leave(h->d, &owner);
    return NULL;
}

static void in_flight(void)
{
    for (unsigned mode = 0; mode < 3; ++mode) {
    struct fixture f;
    setup(&f);
    prefix(&f, 4);
    struct held h = { .d = &f.delivery, .before_reserve = mode == 2 };
    assert(!pthread_mutex_init(&h.mu, NULL));
    assert(!pthread_cond_init(&h.cv, NULL));
    pthread_t thread;
    assert(!pthread_create(&thread, NULL, hold_publisher, &h));
    assert(!pthread_mutex_lock(&h.mu));
    while (!h.reserved)
        assert(!pthread_cond_wait(&h.cv, &h.mu));
    assert(sd_delivery_close(&f.delivery) == DELIVERY_OK);
    struct sd_delivery_mark mark;
    assert(sd_delivery_seal(&f.delivery, &mark) == DELIVERY_WAIT);
    enum action a;
    assert(commit(&f, &a) == DELIVERY_WAIT && a == NONE);
    if (mode == 1) {
        sd_delivery_expire(&f.delivery);
        blocked(&f);
    }
    h.release = true;
    assert(!pthread_cond_signal(&h.cv));
    assert(!pthread_mutex_unlock(&h.mu));
    assert(!pthread_join(thread, NULL));
    if (mode == 1) {
        assert(h.result == DELIVERY_FAIL);
    } else {
        assert(h.result == DELIVERY_OK);
        struct sd_observer_event e = take(&f);
        deliver(&f, &e);
        assert(sd_delivery_seal(&f.delivery, &mark) == DELIVERY_OK);
        assert(sd_delivery_accept_mark(&f.delivery, &mark) == DELIVERY_OK);
        assert(commit(&f, &a) == DELIVERY_OK && a == START_FILES);
    }
    assert(!pthread_cond_destroy(&h.cv));
    assert(!pthread_mutex_destroy(&h.mu));
    cleanup(&f);
    }
}

static void *fault_thread(void *arg)
{
    sd_delivery_fault(arg);
    return NULL;
}

static void failures(void)
{
    struct fixture f;
    struct sd_delivery_mark mark;
    struct sd_observer_event e, old;
    struct sd_delivery_ticket ticket;
    struct sd_delivery_producer producer;
    enum action a;
    pthread_t thread;

    setup(&f);
    prefix(&f, 5);
    mark = seal(&f);
    assert(sd_delivery_accept_mark(&f.delivery, &mark) == DELIVERY_OK);
    assert(!pthread_create(&thread, NULL, fault_thread, &f.delivery));
    assert(!pthread_join(thread, NULL));
    blocked(&f); /* danger after mark but before decision */
    cleanup(&f);

    for (unsigned field = 0; field < 6; ++field) {
        setup(&f);
        prefix(&f, 5);
        mark = seal(&f);
        switch (field) {
        case 0: ++mark.boot; break;
        case 1: ++mark.batch; break;
        case 2: ++mark.media; break;
        case 3: ++mark.init; break;
        case 4: ++mark.write; break;
        default: ++mark.last; break;
        }
        assert(sd_delivery_accept_mark(&f.delivery, &mark) == DELIVERY_FAIL);
        blocked(&f);
        cleanup(&f);
    }

    setup(&f);
    prefix(&f, 5);
    mark = seal(&f);
    assert(sd_delivery_accept_mark(&f.delivery, &mark) == DELIVERY_OK);
    assert(sd_delivery_accept_mark(&f.delivery, &mark) == DELIVERY_FAIL);
    blocked(&f);
    cleanup(&f);

    setup(&f);
    prefix(&f, 5);
    mark = seal(&f);
    (void)mark;
    assert(sd_delivery_enter(&f.delivery, &producer, &old) == DELIVERY_FAIL);
    blocked(&f);
    cleanup(&f);

    setup(&f);
    /* Queue capacity is real: fifth successful reservation cannot publish. */
    for (unsigned i = 0; i < SD_DELIVERY_CAP; ++i)
        enqueue(&f, OBS_CLOSE_BATCH, 0, 0);
    assert(sd_delivery_enter(&f.delivery, &producer, &e) == DELIVERY_OK);
    e.kind = OBS_CLOSE_BATCH;
    assert(sd_delivery_reserve(&f.delivery, &producer, &e, &ticket) == DELIVERY_OK);
    assert(ticket.seq == SD_DELIVERY_CAP + 1 && f.delivery.last == ticket.seq);
    assert(sd_delivery_publish(&f.delivery, &ticket) == DELIVERY_FAIL);
    assert(f.delivery.last == ticket.seq); /* failure cannot un-issue seq */
    blocked(&f);
    cleanup(&f);

    setup(&f);
    enqueue(&f, OBS_CLOSE_BATCH, 0, 0);
    enqueue(&f, OBS_LINUX_FENCED, 0, 0);
    old = take(&f);
    e = take(&f);
    assert(sd_delivery_observe(&f.delivery, &e) == DELIVERY_FAIL); /* gap/reorder */
    (void)old;
    blocked(&f);
    cleanup(&f);

    setup(&f);
    enqueue(&f, OBS_CLOSE_BATCH, 0, 0);
    old = take(&f);
    deliver(&f, &old);
    assert(sd_delivery_observe(&f.delivery, &old) == DELIVERY_FAIL);
    blocked(&f);
    cleanup(&f);

    setup(&f);
    prefix(&f, 5);
    mark = seal(&f);
    assert(sd_delivery_accept_mark(&f.delivery, &mark) == DELIVERY_OK);
    sd_delivery_expire(&f.delivery);
    assert(commit(&f, &a) == DELIVERY_FAIL && a == NONE);
    cleanup(&f);
}

static void integrity_and_hidden(void)
{
    struct fixture f;
    struct sd_observer_event e;
    enum action a;
    for (unsigned field = 0; field < 10; ++field) {
        setup(&f);
        enqueue(&f, OBS_CLOSE_BATCH, 0, 0);
        e = take(&f);
        switch (field) {
        case 0: ++e.boot; break;
        case 1: ++e.batch; break;
        case 2: ++e.media; break;
        case 3: ++e.init; break;
        case 4: ++e.write; break;
        case 5: e.kind = OBS_LINUX_FENCED; break;
        case 6: ++e.a; break;
        case 7: ++e.b; break;
        case 8: ++e.evidence_id; break;
        default: e.completion = OBS_COMPLETION_FAILED; break;
        }
        assert(sd_delivery_observe(&f.delivery, &e) == DELIVERY_FAIL);
        blocked(&f);
        cleanup(&f);
    }

    /* Bounded journal exhaustion cannot overwrite a missing delivery. */
    setup(&f);
    for (unsigned i = 0; i < SD_DELIVERY_JOURNAL_CAP; ++i) {
        enqueue(&f, OBS_CLOSE_BATCH, 0, 0);
        e = take(&f); /* simulate loss */
    }
    struct sd_delivery_ticket t;
    struct sd_delivery_producer producer;
    assert(sd_delivery_enter(&f.delivery, &producer, &e) == DELIVERY_OK);
    e.kind = OBS_CLOSE_BATCH;
    assert(sd_delivery_reserve(&f.delivery, &producer, &e, &t) == DELIVERY_FAIL);
    blocked(&f);
    cleanup(&f);

    /* Independent synthetic physical state changes without any registration:
     * this trusted-source failure is indistinguishable and NOT detected. */
    setup(&f);
    prefix(&f, 5);
    unsigned physical_media_generation = 1, source_generation = 1;
    ++physical_media_generation; /* deliberately invisible to source */
    assert(physical_media_generation != source_generation);
    struct sd_delivery_mark mark = seal(&f);
    assert(sd_delivery_accept_mark(&f.delivery, &mark) == DELIVERY_OK);
    assert(commit(&f, &a) == DELIVERY_OK && a == START_FILES);
    cleanup(&f);
}

static void counters_and_stale_token(void)
{
    struct fixture f;
    struct sd_delivery_producer p;
    struct sd_observer_event e;
    struct sd_delivery_ticket t;
    for (unsigned which = 0; which < 3; ++which) {
        setup(&f);
        if (which == 0) f.delivery.last = UINT64_MAX - 1;
        if (which == 1) f.delivery.init = UINT64_MAX;
        if (which == 2) f.delivery.write = UINT64_MAX;
        assert(sd_delivery_enter(&f.delivery, &p, &e) == DELIVERY_OK);
        e.kind = which == 0 ? OBS_CLOSE_BATCH :
                 which == 1 ? OBS_INIT_START : OBS_WRITE_OK;
        assert(sd_delivery_reserve(&f.delivery, &p, &e, &t) == DELIVERY_FAIL);
        blocked(&f);
        cleanup(&f);
    }
    setup(&f);
    f.delivery.producer_next = UINT64_MAX;
    assert(sd_delivery_enter(&f.delivery, &p, &e) == DELIVERY_FAIL);
    blocked(&f);
    cleanup(&f);

    setup(&f);
    assert(sd_delivery_enter(&f.delivery, &p, &e) == DELIVERY_OK);
    emit(&f, OBS_INIT_START, 0, 0);
    e.kind = OBS_CLOSE_BATCH; /* token captured before INIT, not relabelled */
    assert(sd_delivery_reserve(&f.delivery, &p, &e, &t) == DELIVERY_FAIL);
    blocked(&f);
    cleanup(&f);
}

static void recovery_and_decision_boundary(void)
{
    struct fixture f;
    enum action a;
    setup(&f);
    emit(&f, OBS_WRITE_BEGIN, 3, 0);
    emit(&f, OBS_ATTEMPT_ERROR, 0, 0);
    emit(&f, OBS_INIT_START, 0, 0);
    emit(&f, OBS_INIT_OK, 0, 0);
    emit(&f, OBS_WRITE_OK, 3, 0);
    emit(&f, OBS_CLOSE_BATCH, 0, 0);
    emit(&f, OBS_RTOS_FENCED, 0, 0);
    emit(&f, OBS_LINUX_FENCED, 0, 0);
    emit(&f, OBS_SYNC_OK, 0, 0);
    emit(&f, OBS_DIRTY_CLEAR, 0, 0);
    emit(&f, OBS_SD_BEGIN, 0, 0);
    emit(&f, OBS_SD_SAMPLE, SD_CMD13_R1, 0x900);
    emit(&f, OBS_SD_SAMPLE, SD_STATUS_BYTE22, 0);
    emit(&f, OBS_SD_SAMPLE, SD_PERF4, 0);
    emit(&f, OBS_SD_SAMPLE, SD_PERF260, 0);
    emit(&f, OBS_SD_SAMPLE, SD_CMD13_R1, 0x900);
    struct sd_delivery_mark mark = seal(&f);
    assert(mark.init == 13 && mark.write == 1);
    assert(sd_delivery_accept_mark(&f.delivery, &mark) == DELIVERY_OK);
    assert(commit(&f, &a) == DELIVERY_OK && a == START_FILES);
    assert(f.drain.blocks == 3 && f.r.choice.owner == FILES);
    /* A fault serialized after the decision cannot recall START_FILES. */
    sd_delivery_fault(&f.delivery);
    assert(f.r.choice.owner == FILES);
    cleanup(&f);
}

static void late_ready_after_drain(void)
{
    for (unsigned lost = 0; lost < 2; ++lost) {
        struct fixture f = { .r = { .choice = { .boot = BOOT } } };
        struct linux_link linux_side = { .choice = { .boot = BOOT } };
        struct frame hello, ready;
        enum action a;
        assert(rtos_tick(&f.r, BOOT, &hello) == SEND_HELLO);
        assert(linux_rx(&linux_side, BOOT, hello.data, sizeof hello.data) == NONE);
        assert(linux_tick(&linux_side, BOOT, true, &ready) == SEND_READY);
        assert(rtos_local(&f.r, BOOT, BOOT, REQUEST_RNDIS, &f.out) == NONE);
        assert(sd_delivery_init(&f.delivery, &f.drain, &f.r, BOOT, BATCH, 11, 12));
        prefix(&f, 5);
        struct sd_delivery_mark mark = seal(&f);
        assert(sd_delivery_accept_mark(&f.delivery, &mark) == DELIVERY_OK);
        assert(commit(&f, &a) == DELIVERY_OK && a == NONE);
        assert(f.drain.phase == DRAINED && f.r.choice.released &&
               !f.r.choice.ready && f.r.choice.owner == UNDECIDED &&
               f.delivery.committed && f.delivery.closed && !f.delivery.failed);

        if (lost)
            sd_delivery_fault(&f.delivery);
        /* READY is a genuine Linux frame; RTOS decisions share the delivery
         * mutex with the fault path and commit. */
        assert(!pthread_mutex_lock(&f.delivery.mu));
        a = rtos_rx(&f.r, BOOT, ready.data, sizeof ready.data, &f.out);
        if (lost) {
            assert(a == NONE && f.r.choice.owner == UNDECIDED &&
                   !f.r.choice.ready && f.drain.phase == DRAIN_BLOCKED);
        } else {
            assert(a == SEND_GRANT && f.r.choice.owner == LINUX_USB &&
                   f.r.choice.ready && f.drain.phase == DRAINED);
        }
        assert(!pthread_mutex_unlock(&f.delivery.mu));
        if (!lost) {
            assert(linux_rx(&linux_side, BOOT, f.out.data, sizeof f.out.data) == START_LINUX_USB);
            a = SEND_GRANT;
            assert(commit(&f, &a) == DELIVERY_FAIL && a == NONE);
            assert(f.r.choice.owner == LINUX_USB);
        }
        cleanup(&f);
    }
}

static void action_clearing(void)
{
    const enum action previous[] = { START_FILES, SEND_GRANT };
    for (unsigned i = 0; i < 2; ++i) {
        struct fixture f;
        enum action a = previous[i];
        setup(&f);
        assert(commit(&f, &a) == DELIVERY_WAIT && a == NONE);
        assert(f.r.choice.owner == UNDECIDED);
        sd_delivery_fault(&f.delivery);
        a = previous[i];
        assert(commit(&f, &a) == DELIVERY_FAIL && a == NONE);
        assert(f.r.choice.owner == UNDECIDED && f.drain.phase == DRAIN_BLOCKED);
        cleanup(&f);

        setup(&f);
        prefix(&f, 5);
        struct sd_delivery_mark mark = seal(&f);
        assert(sd_delivery_accept_mark(&f.delivery, &mark) == DELIVERY_OK);
        a = previous[i];
        assert(commit(&f, &a) == DELIVERY_OK && a == START_FILES);
        a = previous[i];
        assert(commit(&f, &a) == DELIVERY_FAIL && a == NONE);
        assert(f.r.choice.owner == FILES); /* cannot repeat/undo the action */
        cleanup(&f);
    }
}

int main(void)
{
    action_clearing();
    critical_lost_change();
    success_and_tail();
    in_flight();
    failures();
    integrity_and_hidden();
    counters_and_stale_token();
    recovery_and_decision_boundary();
    late_ready_after_drain();
    puts("PASS sd-delivery: tail/mark, in-flight, loss, fault, queue, ordering, integrity, hidden limit, late READY, action clearing");
    return 0;
}
