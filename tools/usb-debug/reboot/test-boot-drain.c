/* Compare the two-sided card barrier with an oracle based on event positions. */
#include "boot-drain.h"
#undef NDEBUG
#include <assert.h>
#include <stdio.h>

#define BOOT UINT64_C(0x200000007)
#define BATCH UINT64_C(0x300000002)
enum event { LINUX_HOLD, RTOS_HOLD, ACK, READY, TIMEOUT, FAIL, STALE, PRIOR, COUNT };
static unsigned schedules, files, grants, revoked;
static const struct sd_trace plain = {
    BOOT, BATCH, 5, {{SD_CMD13_R1, 0x900}, {SD_STATUS_BYTE22, 0x10},
                    {SD_PERF4, 0}, {SD_PERF260, 0}, {SD_CMD13_R1, 0x900}}
};
static const struct flush_result ok = { .checks = ALL_FLUSH_CHECKS, .sd = &plain };

static void run(const unsigned order[COUNT])
{
    unsigned pos[COUNT];
    for (unsigned i = 0; i < COUNT; ++i)
        pos[order[i]] = i;
    unsigned first = pos[READY] < pos[TIMEOUT] ? pos[READY] : pos[TIMEOUT];
    unsigned commit = first > pos[ACK] ? first : pos[ACK];
    bool flushed = pos[LINUX_HOLD] < pos[ACK] && pos[RTOS_HOLD] < pos[ACK];
    bool allowed = flushed && commit < pos[FAIL];
    /* A READY alone cannot beat the deadline while the card is busy. */
    enum action expected = commit < pos[TIMEOUT] ? SEND_GRANT : START_FILES;

    struct rtos_link r = { .choice = { .boot = BOOT } };
    struct linux_link l = { .choice = { .boot = BOOT } };
    struct drain d = {0};
    struct frame h, q, g;
    assert(rtos_tick(&r, BOOT, &h) == SEND_HELLO);
    assert(linux_rx(&l, BOOT, h.data, sizeof h.data) == NONE);
    assert(linux_tick(&l, BOOT, true, &q) == SEND_READY);
    assert(rtos_local(&r, BOOT, BOOT, REQUEST_RNDIS, &g) == NONE);
    assert(drain_begin(&d, &r, BOOT, BATCH));
    for (unsigned i = 0; i < COUNT; ++i) {
        enum action out;
        if (order[i] == READY) {
            out = rtos_rx(&r, BOOT, q.data, sizeof q.data, &g);
        } else if (order[i] == TIMEOUT) {
            out = rtos_local(&r, BOOT, BOOT, USE_FILES, &g);
        } else {
            enum drain_report report = order[i] == LINUX_HOLD ? LINUX_FENCED :
                order[i] == RTOS_HOLD ? RTOS_FENCED :
                order[i] == FAIL ? DRAIN_FAILED : FLUSH_DONE;
            out = drain_report(&d, &r, BOOT, order[i] == STALE ? 7 : BOOT,
                               order[i] == PRIOR ? 2 : BATCH, report,
                               report == FLUSH_DONE ? &ok : NULL, &g);
        }
        assert(out == (allowed && i == commit ? expected : NONE));
        enum owner owner = expected == SEND_GRANT ? LINUX_USB : FILES;
        assert(r.choice.owner == (allowed && i >= commit ? owner : UNDECIDED));
        if (out == SEND_GRANT)
            assert(linux_rx(&l, BOOT, g.data, sizeof g.data) == START_LINUX_USB);
        files += out == START_FILES;
        grants += out == SEND_GRANT;
    }
    revoked += flushed && pos[ACK] < pos[FAIL] && pos[FAIL] < first;
    ++schedules;
}

static void permute(unsigned order[COUNT], unsigned used, unsigned depth)
{
    if (depth == COUNT) {
        run(order);
        return;
    }
    for (unsigned i = 0; i < COUNT; ++i)
        if (!(used & (1u << i))) {
            order[depth] = i;
            permute(order, used | (1u << i), depth + 1);
        }
}

static void reject(const struct flush_result *bad, bool after)
{
    struct rtos_link r = { .choice = { .boot = BOOT } };
    struct drain d = {0};
    struct frame g;
    assert(rtos_local(&r, BOOT, BOOT, REQUEST_RNDIS, &g) == NONE);
    assert(drain_begin(&d, &r, BOOT, BATCH));
    assert(drain_report(&d, &r, BOOT, BOOT, BATCH, LINUX_FENCED, NULL, &g) == NONE);
    assert(drain_report(&d, &r, BOOT, BOOT, BATCH, RTOS_FENCED, NULL, &g) == NONE);
    assert(drain_report(&d, &r, BOOT, BOOT, 2, FLUSH_DONE, bad, &g) == NONE);
    assert(d.phase == FLUSH_PENDING);
    if (after) {
        assert(drain_report(&d, &r, BOOT, BOOT, BATCH, FLUSH_DONE, &ok, &g) == NONE);
        assert(d.phase == DRAINED);
    }
    assert(drain_report(&d, &r, BOOT, BOOT, BATCH, FLUSH_DONE, bad, &g) == NONE);
    assert(d.phase == DRAIN_BLOCKED && !r.choice.boot);
    assert(drain_report(&d, &r, BOOT, BOOT, BATCH, FLUSH_DONE, &ok, &g) == NONE);
    assert(rtos_local(&r, BOOT, BOOT, USE_FILES, &g) == NONE);
    assert(r.choice.owner == UNDECIDED);
}

static void check_results(void)
{
    const struct flush_result bad[] = {
        { .checks = ALL_FLUSH_CHECKS }, /* no SD observations */
        { .checks = ALL_FLUSH_CHECKS, .sd = &plain, .sync_error = 0xfffffff4 },
        { .checks = ALL_FLUSH_CHECKS, .sd = &plain, .write_error = 1, .requested = 1, .completed = 1 },
        { .checks = ALL_FLUSH_CHECKS, .sd = &plain, .requested = UINT64_C(0x100000001), .completed = 1 },
        { .checks = ALL_FLUSH_CHECKS, .sd = &plain, .requested = 1, .completed = 2 },
        { .checks = 31, .sd = &plain }, /* legacy MEDIA_READY | CACHE_SAFE */
        { .checks = UINT32_MAX, .sd = &plain }
    };
    for (unsigned after = 0; after <= 1; ++after) {
        reject(NULL, after);
        for (unsigned i = 0; i < sizeof bad / sizeof *bad; ++i)
            reject(&bad[i], after);
        for (unsigned bits = 0; bits < ALL_FLUSH_CHECKS; ++bits) {
            struct flush_result incomplete = { .checks = bits, .sd = &plain };
            reject(&incomplete, after);
        }
    }
    struct flush_result changed = ok;
    changed.requested = changed.completed = 1;
    reject(&changed, true);
    puts("PASS flush: missing, inconsistent and incomplete evidence before/after release");
}

static void check_sd(void)
{
    const struct sd_trace cached = {
        BOOT, BATCH, 10, {{SD_CMD13_R1, 0xe00}, {SD_CMD13_R1, 0xf00},
                         {SD_CMD13_R1, 0x900}, {SD_STATUS_BYTE22, 4},
                         {SD_PERF4, 1}, {SD_PERF260, 1}, {SD_WRITE261, 1},
                         {SD_BUSY_END_MS, 1000}, {SD_READ261, 0}, {SD_CMD13_R1, 0x900}}
    };
    struct sd_trace t = cached;
    struct flush_result proof = { .checks = ALL_FLUSH_CHECKS, .sd = &t };
    struct rtos_link r = { .choice = { .boot = BOOT } };
    struct drain d = {0};
    struct frame g;
    assert(rtos_local(&r, BOOT, BOOT, USE_FILES, &g) == NONE);
    assert(drain_begin(&d, &r, BOOT, BATCH));
    assert(drain_report(&d, &r, BOOT, BOOT, BATCH, LINUX_FENCED, NULL, &g) == NONE);
    assert(drain_report(&d, &r, BOOT, BOOT, BATCH, RTOS_FENCED, NULL, &g) == NONE);
    assert(drain_report(&d, &r, BOOT, BOOT, BATCH, FLUSH_DONE, &proof, &g) == START_FILES);
    reject(&proof, true); /* cache support changed since the accepted plain trace */
    t = plain;
    t.samples[1].value = 8; /* still uncached, but not the original SD Status */
    reject(&proof, true);

    for (unsigned i = 0; i < cached.count; ++i) {
        t = cached;
        t.count = i;
        reject(&proof, false);
        t = cached;
        t.samples[i].kind = SD_INVALID;
        reject(&proof, false);
    }
    for (unsigned bit = 0; bit < 32; ++bit) {
        t = cached;
        t.samples[9].value ^= UINT32_C(1) << bit;
        reject(&proof, false);
    }
    /* A subsequent clean R1 cannot erase an earlier programming error.
     * The middle observations include mismatched cache capabilities, a
     * disabled cache of unknown history and a flush that never cleared. */
    const unsigned changes[][2] = {
        {0, 0x80e00}, {2, 0xf00}, {3, 0}, {4, 0}, {5, 0},
        {6, 0}, {7, 1001}, {8, 1}, {9, 0x800}
    };
    for (unsigned i = 0; i < sizeof changes / sizeof *changes; ++i) {
        t = cached;
        t.samples[changes[i][0]].value = changes[i][1];
        reject(&proof, false);
    }
    t = cached;
    t.samples[7] = cached.samples[8];
    t.samples[8] = cached.samples[7];
    reject(&proof, false);
    t = plain;
    t.count = 17;
    reject(&proof, false);
    t = plain;
    t.samples[t.count++] = (struct sd_sample){ SD_INVALID, 0 };
    reject(&proof, false);
    t = plain;
    t.boot = 7;
    reject(&proof, false);
    t = plain;
    t.batch = 2;
    reject(&proof, false);
    puts("PASS SD trace: native R1, cache support, flush ordering, time, readback and origin");
}

int main(void)
{
    check_results();
    check_sd();
    unsigned order[COUNT];
    permute(order, 0, 0);
    assert(schedules == 40320 && files && grants && revoked);
    printf("PASS boot-drain: %u schedules; files=%u linux=%u blocked=%u "
           "lost-fence-after-flush-before-decision=%u\n",
           schedules, files, grants, schedules - files - grants, revoked);
    return 0;
}
