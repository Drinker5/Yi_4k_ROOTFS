/* Compare the two-sided card barrier with an oracle based on event positions. */
#include "boot-drain.h"
#undef NDEBUG
#include <assert.h>
#include <stdio.h>

#define BOOT UINT64_C(0x200000007)
#define BATCH UINT64_C(0x300000002)
enum event { LINUX_HOLD, RTOS_HOLD, ACK, READY, TIMEOUT, FAIL, STALE, PRIOR, COUNT };
static unsigned schedules, files, grants, revoked;
static const struct flush_result ok = { .checks = ALL_FLUSH_CHECKS };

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
        { .checks = ALL_FLUSH_CHECKS, .sync_error = 0xfffffff4 },
        { .checks = ALL_FLUSH_CHECKS, .write_error = 1, .requested = 1, .completed = 1 },
        { .checks = ALL_FLUSH_CHECKS, .requested = UINT64_C(0x100000001), .completed = 1 },
        { .checks = ALL_FLUSH_CHECKS, .requested = 1, .completed = 2 },
        { .checks = UINT32_MAX }
    };
    for (unsigned after = 0; after <= 1; ++after) {
        reject(NULL, after);
        for (unsigned i = 0; i < sizeof bad / sizeof *bad; ++i)
            reject(&bad[i], after);
        for (unsigned bits = 0; bits < ALL_FLUSH_CHECKS; ++bits) {
            struct flush_result incomplete = { .checks = bits };
            reject(&incomplete, after);
        }
    }
    struct flush_result changed = { .checks = ALL_FLUSH_CHECKS, .requested = 1, .completed = 1 };
    reject(&changed, true);
    puts("PASS flush: missing, inconsistent and incomplete evidence before/after release");
}

int main(void)
{
    check_results();
    unsigned order[COUNT];
    permute(order, 0, 0);
    assert(schedules == 40320 && files && grants && revoked);
    printf("PASS boot-drain: %u schedules; files=%u linux=%u blocked=%u "
           "lost-fence-after-flush-before-decision=%u\n",
           schedules, files, grants, schedules - files - grants, revoked);
    return 0;
}
