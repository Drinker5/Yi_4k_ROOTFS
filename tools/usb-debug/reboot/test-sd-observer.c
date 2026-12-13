/* Synthetic event histories; no firmware, hardware, threads or device I/O. */
#include "sd-observer.h"
#undef NDEBUG
#include <assert.h>
#include <stdio.h>

#define BOOT UINT64_C(0x200000007)
#define BATCH UINT64_C(0x300000002)

struct fixture {
    struct rtos_link r;
    struct drain d;
    struct sd_observer o;
    struct frame out;
};

static void setup(struct fixture *f)
{
    *f = (struct fixture){ .r = { .choice = { .boot = BOOT } } };
    assert(rtos_local(&f->r, BOOT, BOOT, USE_FILES, &f->out) == NONE);
    assert(sd_observer_begin(&f->o, &f->d, &f->r, BOOT, BATCH, 11, 12));
}

static struct sd_observer_event token(const struct fixture *f,
                                      enum sd_observer_kind kind)
{
    return (struct sd_observer_event){
        .boot = BOOT, .batch = BATCH, .seq = f->o.next, .media = f->o.media,
        .init = f->o.init, .write = f->o.write, .kind = kind
    };
}

static bool send(struct fixture *f, enum sd_observer_kind kind,
                 uint64_t a, uint64_t b)
{
    struct sd_observer_event e = token(f, kind);
    e.a = a;
    e.b = b;
    if (kind == OBS_SD_SAMPLE) {
        e.evidence_id = e.seq;
        e.completion = OBS_COMPLETION_OK;
    }
    return sd_observer_event(&f->o, BOOT, &e);
}

static void fences(struct fixture *f, bool linux_first)
{
    assert(send(f, OBS_CLOSE_BATCH, 0, 0));
    assert(send(f, linux_first ? OBS_LINUX_FENCED : OBS_RTOS_FENCED, 0, 0));
    assert(sd_observer_commit(&f->o, BOOT, &f->out) == NONE);
    assert(f->r.choice.owner == UNDECIDED);
    assert(send(f, linux_first ? OBS_RTOS_FENCED : OBS_LINUX_FENCED, 0, 0));
    assert(send(f, OBS_SYNC_OK, 0, 0));
    assert(send(f, OBS_DIRTY_CLEAR, 0, 0));
    assert(send(f, OBS_SD_BEGIN, 0, 0));
}

static void cached(struct fixture *f, unsigned count)
{
    const struct sd_sample samples[] = {
        {SD_CMD13_R1, 0x900}, {SD_STATUS_BYTE22, 4}, {SD_PERF4, 1},
        {SD_PERF260, 1}, {SD_WRITE261, 1}, {SD_BUSY_END_MS, 17},
        {SD_READ261, 0}, {SD_CMD13_R1, 0x900}
    };
    assert(count <= sizeof samples / sizeof samples[0]);
    for (unsigned i = 0; i < count; ++i)
        assert(send(f, OBS_SD_SAMPLE, samples[i].kind, samples[i].value));
}

static void blocked(struct fixture *f)
{
    assert(f->o.failed && f->d.phase == DRAIN_BLOCKED);
    assert(sd_observer_commit(&f->o, BOOT, &f->out) == NONE);
    assert(f->r.choice.owner == UNDECIDED);
}

static void success(void)
{
    for (unsigned order = 0; order < 2; ++order) {
        struct fixture f;
        setup(&f);
        /* Integration seam for reinit: callers can replay actual observations.
         * INIT_OK alone supplies neither CMD13 nor any cache proof. */
        assert(send(&f, OBS_WRITE_BEGIN, 3, 0));
        assert(send(&f, OBS_ATTEMPT_ERROR, 0, 0));
        assert(send(&f, OBS_INIT_START, 0, 0));
        assert(send(&f, OBS_INIT_OK, 0, 0));
        assert(send(&f, OBS_WRITE_OK, 3, 0));
        assert(f.o.init == 13 && f.o.write == 1);
        assert(send(&f, OBS_WRITE_BEGIN, 2, 0));
        assert(send(&f, OBS_WRITE_OK, 2, 0));
        fences(&f, order != 0);
        cached(&f, 8);
        assert(sd_observer_commit(&f.o, BOOT, &f.out) == START_FILES);
        assert(f.d.phase == DRAINED && f.d.blocks == 5);
    }
    struct fixture empty;
    setup(&empty);
    fences(&empty, true);
    cached(&empty, 8);
    assert(sd_observer_commit(&empty.o, BOOT, &empty.out) == START_FILES);
    assert(empty.d.blocks == 0);
}

static void incompleteness(void)
{
    struct fixture f;
    setup(&f);
    assert(sd_observer_commit(&f.o, BOOT, &f.out) == NONE);
    assert(send(&f, OBS_WRITE_BEGIN, 1, 0));
    assert(sd_observer_commit(&f.o, BOOT, &f.out) == NONE);
    assert(send(&f, OBS_WRITE_OK, 1, 0));
    fences(&f, true);
    cached(&f, 7); /* no final CMD13: receiver, not observer, rejects */
    assert(sd_observer_commit(&f.o, BOOT, &f.out) == NONE);
    blocked(&f);
    setup(&f);
    assert(send(&f, OBS_WRITE_BEGIN, 1, 0));
    assert(send(&f, OBS_INIT_START, 0, 0));
    assert(send(&f, OBS_INIT_OK, 0, 0));
    assert(send(&f, OBS_WRITE_OK, 1, 0));
    fences(&f, false);
    /* No synthetic readiness is created by INIT_OK. */
    assert(f.o.trace.count == 0);
    assert(sd_observer_commit(&f.o, BOOT, &f.out) == NONE);
    blocked(&f);
}

static void faults(void)
{
    const enum sd_observer_kind faults[] = {
        OBS_WRITE_FAILED, OBS_LOST, OBS_MEDIA_CHANGED, OBS_EXCLUSION_LOST,
        OBS_SYNC_FAILED, OBS_DIRTY_UNKNOWN
    };
    for (unsigned i = 0; i < sizeof faults / sizeof faults[0]; ++i) {
        struct fixture f;
        setup(&f);
        assert(!send(&f, faults[i], 0, 0));
        blocked(&f);
        assert(!send(&f, OBS_WRITE_OK, 1, 0));
    }
    struct fixture f;
    setup(&f);
    assert(send(&f, OBS_WRITE_BEGIN, 2, 0));
    assert(!send(&f, OBS_WRITE_OK, 1, 0));
    blocked(&f);
    setup(&f);
    assert(send(&f, OBS_WRITE_BEGIN, UINT64_MAX, 0));
    assert(send(&f, OBS_WRITE_OK, UINT64_MAX, 0));
    assert(!send(&f, OBS_WRITE_BEGIN, 1, 0));
    blocked(&f);
    setup(&f);
    assert(send(&f, OBS_WRITE_BEGIN, 1, 0));
    assert(!send(&f, OBS_CLOSE_BATCH, 0, 0));
    blocked(&f);
    setup(&f);
    fences(&f, true);
    assert(!send(&f, OBS_WRITE_BEGIN, 1, 0)); /* inter-phase write */
    blocked(&f);
    setup(&f);
    fences(&f, true);
    assert(!send(&f, OBS_INIT_START, 0, 0));
    blocked(&f);
    setup(&f);
    fences(&f, true);
    for (unsigned i = 0; i < 16; ++i)
        assert(send(&f, OBS_SD_SAMPLE, SD_CMD13_R1, 0xe00));
    assert(!send(&f, OBS_SD_SAMPLE, SD_CMD13_R1, 0x900));
    blocked(&f);
    setup(&f);
    fences(&f, true);
    assert(!send(&f, OBS_SD_SAMPLE, SD_INVALID, 0));
    blocked(&f);
}

static void boundaries(void)
{
    struct fixture f;
    setup(&f);
    assert(send(&f, OBS_CLOSE_BATCH, 0, 0));
    assert(send(&f, OBS_LINUX_FENCED, 0, 0));
    assert(!send(&f, OBS_SYNC_OK, 0, 0));
    blocked(&f);
    setup(&f);
    assert(send(&f, OBS_CLOSE_BATCH, 0, 0));
    assert(send(&f, OBS_LINUX_FENCED, 0, 0));
    assert(send(&f, OBS_RTOS_FENCED, 0, 0));
    assert(sd_observer_commit(&f.o, BOOT, &f.out) == NONE); /* no sync */
    assert(send(&f, OBS_SYNC_OK, 0, 0));
    assert(sd_observer_commit(&f.o, BOOT, &f.out) == NONE); /* dirty unknown */
    assert(send(&f, OBS_DIRTY_CLEAR, 0, 0));
    assert(sd_observer_commit(&f.o, BOOT, &f.out) == NONE); /* no trace */
    assert(send(&f, OBS_SD_BEGIN, 0, 0));
    for (unsigned i = 0; i < 8; ++i)
        assert(send(&f, OBS_SD_SAMPLE, SD_CMD13_R1, 0xe00));
    cached(&f, 8);
    assert(f.o.trace.count == 16);
    assert(sd_observer_commit(&f.o, BOOT, &f.out) == START_FILES);

    /* A disruption invalidates even a completely filled valid prefix. */
    setup(&f);
    fences(&f, false);
    for (unsigned i = 0; i < 8; ++i)
        assert(send(&f, OBS_SD_SAMPLE, SD_CMD13_R1, 0xe00));
    cached(&f, 8);
    assert(!send(&f, OBS_MEDIA_CHANGED, 0, 0));
    blocked(&f);

    /* Generate a real READY on the Linux side before delivery to RTOS.
     * Compare release with and without subsequent loss of exclusion. */
    for (unsigned lost = 0; lost < 2; ++lost) {
        struct linux_link linux_side = { .choice = { .boot = BOOT } };
        struct frame hello, ready;
        f = (struct fixture){ .r = { .choice = { .boot = BOOT } } };
        assert(rtos_tick(&f.r, BOOT, &hello) == SEND_HELLO);
        assert(linux_rx(&linux_side, BOOT, hello.data, sizeof hello.data) == NONE);
        assert(linux_tick(&linux_side, BOOT, true, &ready) == SEND_READY);
        assert(rtos_local(&f.r, BOOT, BOOT, REQUEST_RNDIS, &f.out) == NONE);
        assert(sd_observer_begin(&f.o, &f.d, &f.r, BOOT, BATCH, 11, 12));
        fences(&f, true);
        cached(&f, 8);
        assert(sd_observer_commit(&f.o, BOOT, &f.out) == NONE);
        assert(f.d.phase == DRAINED && f.r.choice.owner == UNDECIDED);
        if (lost) {
            assert(!send(&f, OBS_EXCLUSION_LOST, 0, 0));
            blocked(&f);
            assert(rtos_rx(&f.r, BOOT, ready.data, sizeof ready.data, &f.out) == NONE);
            assert(f.r.choice.owner == UNDECIDED && !f.r.choice.ready &&
                   f.r.choice.boot == 0 && f.d.phase == DRAIN_BLOCKED);
        } else {
            assert(rtos_rx(&f.r, BOOT, ready.data, sizeof ready.data, &f.out) == SEND_GRANT);
            assert(f.r.choice.owner == LINUX_USB && f.r.choice.ready);
            assert(linux_rx(&linux_side, BOOT, f.out.data, sizeof f.out.data) == START_LINUX_USB);
        }
    }
}

static void evidence_ids(void)
{
    struct fixture f;
    setup(&f);
    fences(&f, true);
    cached(&f, 7);
    struct sd_observer_event e = token(&f, OBS_SD_SAMPLE);
    e.a = SD_CMD13_R1;
    e.b = 0x900;
    e.completion = OBS_COMPLETION_OK;
    e.evidence_id = f.o.evidence_ids[0]; /* old first CMD13, fresh seq */
    assert(!sd_observer_event(&f.o, BOOT, &e));
    assert(f.o.trace.count == 7);
    blocked(&f);

    /* Adjacent contradictory R1 from the same command is not new evidence. */
    setup(&f);
    fences(&f, true);
    assert(send(&f, OBS_SD_SAMPLE, SD_CMD13_R1, 0xe00));
    e = token(&f, OBS_SD_SAMPLE);
    e.a = SD_CMD13_R1;
    e.b = 0x900;
    e.evidence_id = f.o.evidence_ids[0];
    e.completion = OBS_COMPLETION_OK;
    assert(!sd_observer_event(&f.o, BOOT, &e));
    blocked(&f);

    /* Distinct commands may use arbitrary nonmonotonic IDs; WRITE261 and
     * its immediately following busy completion may share their operation. */
    const struct sd_sample samples[] = {
        {SD_CMD13_R1, 0x900}, {SD_STATUS_BYTE22, 4}, {SD_PERF4, 1},
        {SD_PERF260, 1}, {SD_WRITE261, 1}, {SD_BUSY_END_MS, 17},
        {SD_READ261, 0}, {SD_CMD13_R1, 0x900}
    };
    const uint64_t ids[] = {15, 2, UINT64_MAX, 4, 44, 44, 3, 1};
    setup(&f);
    fences(&f, false);
    for (unsigned i = 0; i < 8; ++i) {
        e = token(&f, OBS_SD_SAMPLE);
        e.a = samples[i].kind;
        e.b = samples[i].value;
        e.evidence_id = ids[i];
        e.completion = OBS_COMPLETION_OK;
        assert(sd_observer_event(&f.o, BOOT, &e));
    }
    assert(sd_observer_commit(&f.o, BOOT, &f.out) == START_FILES);

    /* Repeated or contradictory completion after release is not a new
     * observer transaction. Fail closed before any pending decision. */
    for (unsigned repeat = 0; repeat < 2; ++repeat) {
        f = (struct fixture){ .r = { .choice = { .boot = BOOT } } };
        assert(rtos_local(&f.r, BOOT, BOOT, REQUEST_RNDIS, &f.out) == NONE);
        assert(sd_observer_begin(&f.o, &f.d, &f.r, BOOT, BATCH, 11, 12));
        fences(&f, true);
        cached(&f, 8);
        assert(sd_observer_commit(&f.o, BOOT, &f.out) == NONE);
        assert(f.d.phase == DRAINED && f.r.choice.owner == UNDECIDED);
        if (repeat == 0) {
            assert(sd_observer_commit(&f.o, BOOT, &f.out) == NONE);
        } else {
            e = token(&f, OBS_SD_SAMPLE);
            e.a = SD_CMD13_R1;
            e.b = 0x800;
            e.evidence_id = f.o.evidence_ids[7];
            e.completion = OBS_COMPLETION_OK;
            assert(!sd_observer_event(&f.o, BOOT, &e));
        }
        blocked(&f);
    }
}

static void completion(void)
{
    for (unsigned kind = 0; kind < 3; ++kind) {
        struct fixture f;
        setup(&f);
        fences(&f, true);
        struct sd_observer_event e = token(&f, OBS_SD_SAMPLE);
        e.a = SD_CMD13_R1;
        e.b = 0x900; /* stale raw register value cannot prove completion */
        e.evidence_id = kind == 0 ? 0 : 99;
        e.completion = kind == 1 ? OBS_COMPLETION_UNKNOWN :
                       kind == 2 ? OBS_COMPLETION_FAILED : OBS_COMPLETION_OK;
        assert(!sd_observer_event(&f.o, BOOT, &e));
        blocked(&f);
    }
}

static void stale(void)
{
    struct fixture f;
    setup(&f);
    struct sd_observer_event old = token(&f, OBS_WRITE_BEGIN);
    old.a = 1;
    assert(sd_observer_event(&f.o, BOOT, &old));
    assert(!sd_observer_event(&f.o, BOOT, &old)); /* duplicate */
    blocked(&f);
    setup(&f);
    old = token(&f, OBS_WRITE_BEGIN);
    ++old.seq; /* missed event */
    assert(!sd_observer_event(&f.o, BOOT, &old));
    blocked(&f);
    for (unsigned which = 0; which < 5; ++which) {
        setup(&f);
        old = token(&f, OBS_WRITE_BEGIN);
        old.a = 1;
        if (which == 0) ++old.boot;
        if (which == 1) ++old.batch;
        if (which == 2) ++old.media;
        if (which == 3) ++old.init;
        if (which == 4) ++old.write;
        assert(!sd_observer_event(&f.o, BOOT, &old));
        blocked(&f);
    }
    setup(&f);
    assert(send(&f, OBS_WRITE_BEGIN, 1, 0));
    old = token(&f, OBS_WRITE_OK); /* callback from before reinit */
    old.a = 1;
    assert(send(&f, OBS_INIT_START, 0, 0));
    assert(send(&f, OBS_INIT_OK, 0, 0));
    old.seq = f.o.next; /* even relayed at current sequence, origin is old */
    assert(!sd_observer_event(&f.o, BOOT, &old));
    blocked(&f);
    setup(&f);
    assert(send(&f, OBS_WRITE_BEGIN, 1, 0));
    old = token(&f, OBS_SD_SAMPLE);
    assert(send(&f, OBS_WRITE_OK, 1, 0));
    old.seq = f.o.next;
    assert(!sd_observer_event(&f.o, BOOT, &old));
    blocked(&f);
    setup(&f);
    old = token(&f, OBS_CLOSE_BATCH);
    assert(!sd_observer_event(&f.o, 0, &old));
    assert(f.o.failed && f.r.choice.boot == 0);
}

int main(void)
{
    success();
    incompleteness();
    faults();
    boundaries();
    completion();
    evidence_ids();
    stale();
    puts("PASS sd-observer: recovery, empty, fences, incomplete, faults, boundaries, completion, IDs, stale");
    return 0;
}
