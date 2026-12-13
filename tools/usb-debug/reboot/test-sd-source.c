/* Synthetic 19p source contract; no firmware, hardware or transport.
 * The receiver is the unmodified boot-drain.c, not a second implementation.
 */
#include "boot-drain.h"
#undef NDEBUG
#include <assert.h>
#include <stdio.h>

#define BOOT UINT64_C(0x200000007)
#define BATCH UINT64_C(0x300000002)

enum event { ATTEMPT_ERROR, LOGICAL_WRITE_ERROR, REINIT, READY_BEFORE_RETRY,
             WRITE_OK, CARD_CHANGE, LOST_SAMPLE };
struct source {
    struct sd_trace trace;
    bool collecting, invalid, write_ok, ready_before_retry, batch_error;
    bool no_marker_room;
    unsigned seen_generation;
};
struct medium { unsigned write_generation; };

/* Events are supplied by the test, not detected from hardware. A disruption
 * after collection starts poisons this trace and terminates collection. */
static void event(struct source *s, enum event e)
{
    if (s->collecting) {
        s->invalid = true;
        s->no_marker_room = s->trace.count == 16;
        if (!s->no_marker_room)
            s->trace.samples[s->trace.count++] =
                (struct sd_sample){ SD_INVALID, 0 };
        s->collecting = false;
    }
    if (e == LOGICAL_WRITE_ERROR)
        s->batch_error = true; /* Never cleared by later successful writes. */
    if (e == ATTEMPT_ERROR || e == LOGICAL_WRITE_ERROR ||
        e == REINIT || e == CARD_CHANGE)
        s->write_ok = false;
    if (e == READY_BEFORE_RETRY)
        s->ready_before_retry = true;
    if (e == WRITE_OK)
        s->write_ok = true;
}

static void physical_write(struct medium *m, struct source *s, bool notify)
{
    ++m->write_generation;
    if (notify) {
        event(s, WRITE_OK);
        s->seen_generation = m->write_generation;
    }
}

static void begin_trace(struct source *s)
{
    assert(!s->collecting && !s->invalid && s->write_ok);
    s->trace = (struct sd_trace){ .boot = BOOT, .batch = BATCH };
    s->collecting = true;
}

static bool sample(struct source *s, uint32_t kind, uint32_t value)
{
    if (!s->collecting)
        return false;
    if (s->trace.count == 16) {
        /* There is no room for SD_INVALID. The caller must not submit the
         * valid-looking prefix as a completed trace. */
        s->invalid = true;
        s->no_marker_room = true;
        s->collecting = false;
        return false;
    }
    s->trace.samples[s->trace.count++] = (struct sd_sample){ kind, value };
    return true;
}

static const struct sd_sample cached[] = {
    {SD_CMD13_R1, 0x900}, {SD_STATUS_BYTE22, 4}, {SD_PERF4, 1},
    {SD_PERF260, 1}, {SD_WRITE261, 1}, {SD_BUSY_END_MS, 17},
    {SD_READ261, 0}, {SD_CMD13_R1, 0x900}
};

static void collect(struct source *s, unsigned from, unsigned to)
{
    for (unsigned i = from; i < to; ++i)
        assert(sample(s, cached[i].kind, cached[i].value));
}

static void recovery(struct source *s, struct medium *m)
{
    event(s, ATTEMPT_ERROR);
    event(s, REINIT);
    event(s, READY_BEFORE_RETRY);
    assert(s->ready_before_retry && !s->write_ok && !s->collecting);
    physical_write(m, s, true);
}

static enum action receive(const struct sd_trace *trace, bool batch_error,
                           enum drain_phase *phase)
{
    struct rtos_link r = { .choice = { .boot = BOOT } };
    struct drain d = {0};
    struct frame out;
    /* The test models a successful, completely accounted batch and both
     * persistent fences; these are assumptions, not hardware evidence. */
    const struct flush_result proof = {
        .requested = 3, .completed = 3, .checks = ALL_FLUSH_CHECKS,
        .write_error = batch_error ? 1u : 0u, .sd = trace
    };
    assert(rtos_local(&r, BOOT, BOOT, USE_FILES, &out) == NONE);
    assert(drain_begin(&d, &r, BOOT, BATCH));
    assert(drain_report(&d, &r, BOOT, BOOT, BATCH, LINUX_FENCED, NULL, &out) == NONE);
    assert(drain_report(&d, &r, BOOT, BOOT, BATCH, RTOS_FENCED, NULL, &out) == NONE);
    assert(d.phase == FLUSH_PENDING);
    enum action result = drain_report(&d, &r, BOOT, BOOT, BATCH,
                                      FLUSH_DONE, &proof, &out);
    *phase = d.phase;
    assert(r.choice.owner == (result == START_FILES ? FILES : UNDECIDED));
    return result;
}

static void expect(const struct sd_trace *trace, bool batch_error, bool accepted)
{
    enum drain_phase phase;
    assert(receive(trace, batch_error, &phase) == (accepted ? START_FILES : NONE));
    assert(phase == (accepted ? DRAINED : DRAIN_BLOCKED));
}

/* An invalid full buffer cannot carry SD_INVALID. Never submit that prefix.
 * Smaller invalid traces carry SD_INVALID and are rejected by the receiver. */
static const struct sd_trace *submitted_trace(const struct source *s)
{
    const struct sd_trace *trace = &s->trace;
    if (s->invalid) {
        if (s->no_marker_room) {
            assert(trace->count == 16);
            return NULL;
        }
        assert(trace->count && trace->samples[trace->count - 1].kind == SD_INVALID);
    }
    return trace;
}

static void submit(const struct source *s, bool accepted)
{
    expect(submitted_trace(s), s->batch_error, accepted);
}

int main(void)
{
    struct source fresh = {0};
    struct medium fresh_media = {0};
    recovery(&fresh, &fresh_media);
    begin_trace(&fresh);
    collect(&fresh, 0, 8);
    assert(!fresh.invalid);
    submit(&fresh, true);

    /* A failed logical write latches a batch error, unlike a failed internal
     * attempt. Later successful writes and fresh SD evidence cannot erase it. */
    struct source failed = {0};
    struct medium failed_media = {0};
    event(&failed, LOGICAL_WRITE_ERROR);
    recovery(&failed, &failed_media);
    physical_write(&failed_media, &failed, true);
    begin_trace(&failed);
    collect(&failed, 0, 8);
    assert(failed.batch_error && failed.write_ok && !failed.invalid);
    submit(&failed, false);

    /* The earlier readiness is not a trace after WRITE_OK. No FLUSH_DONE
     * leaves the barrier pending; an attempted one without a trace fails. */
    struct source missing = {0};
    struct medium missing_media = {0};
    recovery(&missing, &missing_media);
    assert(missing.ready_before_retry && !missing.collecting);
    expect(NULL, missing.batch_error, false);

    const enum event disruptions[] = { WRITE_OK, REINIT, CARD_CHANGE, LOST_SAMPLE };
    unsigned cases = 0;
    for (unsigned e = 0; e < sizeof disruptions / sizeof disruptions[0]; ++e) {
        for (unsigned boundary = 0; boundary <= 8; ++boundary) {
            struct source s = {0};
            struct medium m = {0};
            recovery(&s, &m);
            begin_trace(&s);
            collect(&s, 0, boundary);
            event(&s, disruptions[e]);
            unsigned stopped = s.trace.count;
            assert(s.invalid && !s.collecting);
            assert(!s.no_marker_room && stopped == boundary + 1);
            assert(s.trace.samples[stopped - 1].kind == SD_INVALID);
            assert(submitted_trace(&s) == &s.trace);
            assert(!sample(&s, SD_CMD13_R1, 0x900));
            assert(s.trace.count == stopped);
            submit(&s, false);
            ++cases;
        }
    }

    /* Same exact submitted bytes/fields: the second history contains a
     * hidden write the source failed to report. The receiver cannot tell. */
    /* A valid 16-sample trace, then two ways to invalidate at capacity:
     * notified disruption, or an extra observation that cannot fit. */
    struct source full = {0};
    struct medium full_media = {0};
    recovery(&full, &full_media);
    begin_trace(&full);
    for (unsigned i = 0; i < 8; ++i)
        assert(sample(&full, SD_CMD13_R1, 0xe00));
    collect(&full, 0, 8);
    assert(full.trace.count == 16);
    submit(&full, true);
    struct source last_slot = {0};
    struct medium last_media = {0};
    recovery(&last_slot, &last_media);
    begin_trace(&last_slot);
    for (unsigned i = 0; i < 8; ++i)
        assert(sample(&last_slot, SD_CMD13_R1, 0xe00));
    collect(&last_slot, 0, 7);
    assert(last_slot.trace.count == 15);
    event(&last_slot, REINIT);
    assert(!last_slot.no_marker_room && last_slot.trace.count == 16);
    assert(last_slot.trace.samples[15].kind == SD_INVALID);
    assert(submitted_trace(&last_slot) == &last_slot.trace);
    submit(&last_slot, false);
    struct source full_event = full, full_extra = full;
    event(&full_event, REINIT);
    assert(full_event.invalid && !full_event.collecting && full_event.trace.count == 16);
    assert(full_event.no_marker_room && submitted_trace(&full_event) == NULL);
    assert(!sample(&full_event, SD_CMD13_R1, 0x900));
    submit(&full_event, false);
    assert(!sample(&full_extra, SD_CMD13_R1, 0x900));
    assert(full_extra.invalid && !full_extra.collecting && full_extra.trace.count == 16);
    assert(full_extra.no_marker_room && submitted_trace(&full_extra) == NULL);
    assert(!sample(&full_extra, SD_CMD13_R1, 0x900));
    submit(&full_extra, false);
    /* The receiver alone would accept the old full prefix: source gating is
     * essential when invalidation cannot be represented in the bounded trace. */
    expect(&full_event.trace, false, true);
    expect(&full_extra.trace, false, true);

    struct source honest = {0}, hidden = {0};
    struct medium honest_media = {0}, hidden_media = {0};
    recovery(&honest, &honest_media);
    recovery(&hidden, &hidden_media);
    begin_trace(&honest);
    begin_trace(&hidden);
    collect(&honest, 0, 4);
    collect(&hidden, 0, 4);
    /* Mutate the independent medium but deliberately omit notification. */
    physical_write(&hidden_media, &hidden, false);
    collect(&honest, 4, 8);
    collect(&hidden, 4, 8);
    assert(hidden_media.write_generation != honest_media.write_generation);
    assert(hidden.seen_generation == honest.seen_generation);
    assert(hidden.seen_generation != hidden_media.write_generation && !hidden.invalid);
    assert(honest.trace.boot == hidden.trace.boot &&
           honest.trace.batch == hidden.trace.batch &&
           honest.trace.count == hidden.trace.count);
    for (unsigned i = 0; i < honest.trace.count; ++i) {
        assert(honest.trace.samples[i].kind == hidden.trace.samples[i].kind);
        assert(honest.trace.samples[i].value == hidden.trace.samples[i].value);
    }
    assert(honest.batch_error == hidden.batch_error);
    submit(&honest, true);
    submit(&hidden, true);
    printf("PASS fresh=1 batch-error=1 missing=1 invalidated=%u "
           "last-slot=1 full-valid=1 full-invalid=2 hidden-identical=2\n", cases);
    return 0;
}
