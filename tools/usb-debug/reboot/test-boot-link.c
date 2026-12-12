/* Offline paired-link tests: frames travel only through local variables. */
#include "boot-link.h"

#undef NDEBUG
#include <assert.h>
#include <stdio.h>

/* Deliberately differ only in the high word. */
#define OLD UINT64_C(0x100000007)
#define NOW UINT64_C(0x200000007)

static unsigned checks;
#define CHECK(expr) do { ++checks; assert(expr); } while (0)

struct pair {
    struct rtos_link r;
    struct linux_link l;
};

static struct pair fresh(uint64_t id)
{
    struct pair p = { .r = { .choice = { .boot = id } },
                      .l = { .choice = { .boot = id } } };
    return p;
}

static void hello(struct pair *p, struct frame *h)
{
    CHECK(rtos_tick(&p->r, NOW, h) == SEND_HELLO);
    CHECK(linux_rx(&p->l, NOW, h->data, sizeof h->data) == NONE);
    CHECK(p->l.hello);
}

static void ready(struct pair *p, struct frame *f)
{
    CHECK(linux_tick(&p->l, NOW, true, f) == SEND_READY);
}

static void test_order(bool ready_first)
{
    struct pair p = fresh(NOW);
    struct frame h, q, g;

    CHECK(linux_tick(&p.l, NOW, true, &q) == NONE);
    CHECK(!p.l.hello);
    hello(&p, &h);
    CHECK(linux_tick(&p.l, NOW, false, &q) == NONE);
    if (ready_first) {
        ready(&p, &q);
        CHECK(rtos_rx(&p.r, NOW, q.data, sizeof q.data, &g) == NONE);
    }
    CHECK(rtos_local(&p.r, NOW, NOW, REQUEST_RNDIS, &g) == NONE);
    CHECK(p.r.choice.owner == UNDECIDED);
    if (ready_first) {
        CHECK(rtos_local(&p.r, NOW, NOW, RELEASED, &g) == SEND_GRANT);
    } else {
        CHECK(rtos_local(&p.r, NOW, NOW, RELEASED, &g) == NONE);
        ready(&p, &q);
        CHECK(rtos_rx(&p.r, NOW, q.data, sizeof q.data, &g) == SEND_GRANT);
    }
    CHECK(p.r.choice.owner == LINUX_USB);
    CHECK(linux_rx(&p.l, NOW, g.data, sizeof g.data) == START_LINUX_USB);
    CHECK(p.l.choice.state == STARTED);
    CHECK(linux_rx(&p.l, NOW, g.data, sizeof g.data) == NONE);
    CHECK(linux_tick(&p.l, NOW, true, &q) == NONE);
    CHECK(rtos_local(&p.r, NOW, NOW, USE_FILES, &g) == NONE);
    CHECK(p.r.choice.owner == LINUX_USB);
}

static void test_loss_and_buffers(void)
{
    struct pair p = fresh(NOW);
    struct frame h, q, g;

    CHECK(rtos_tick(&p.r, NOW, NULL) == NONE);
    CHECK(rtos_tick(&p.r, NOW, &h) == SEND_HELLO); /* first HELLO lost */
    CHECK(rtos_tick(&p.r, NOW, &h) == SEND_HELLO);
    CHECK(linux_rx(&p.l, NOW, h.data, sizeof h.data) == NONE);
    CHECK(linux_rx(&p.l, NOW, h.data, sizeof h.data) == NONE);
    CHECK(linux_tick(&p.l, NOW, true, NULL) == NONE);
    ready(&p, &q); /* READY lost */
    ready(&p, &q);
    CHECK(rtos_local(&p.r, NOW, NOW, REQUEST_RNDIS, &g) == NONE);
    CHECK(rtos_local(&p.r, NOW, NOW, RELEASED, &g) == NONE);
    CHECK(rtos_rx(&p.r, NOW, q.data, sizeof q.data, NULL) == NONE);
    CHECK(p.r.choice.owner == LINUX_USB); /* commit despite missing buffer */
    CHECK(rtos_local(&p.r, NOW, NOW, USE_FILES, &g) == NONE);
    CHECK(rtos_rx(&p.r, NOW, q.data, sizeof q.data, &g) == SEND_GRANT);
    /* Lose this GRANT; duplicate READY recovers it. */
    CHECK(rtos_rx(&p.r, NOW, q.data, sizeof q.data, NULL) == NONE);
    ready(&p, &q);
    CHECK(rtos_rx(&p.r, NOW, q.data, sizeof q.data, &g) == SEND_GRANT);
    CHECK(linux_rx(&p.l, NOW, g.data, sizeof g.data) == START_LINUX_USB);
    CHECK(linux_rx(&p.l, NOW, g.data, sizeof g.data) == NONE);

    /* The other emission site can also run out of output space. */
    p = fresh(NOW);
    hello(&p, &h);
    ready(&p, &q);
    CHECK(rtos_rx(&p.r, NOW, q.data, sizeof q.data, &g) == NONE);
    CHECK(rtos_local(&p.r, NOW, NOW, REQUEST_RNDIS, &g) == NONE);
    CHECK(rtos_local(&p.r, NOW, NOW, RELEASED, NULL) == NONE);
    CHECK(p.r.choice.owner == LINUX_USB);
    CHECK(rtos_rx(&p.r, NOW, q.data, sizeof q.data, &g) == SEND_GRANT);
    CHECK(linux_rx(&p.l, NOW, g.data, sizeof g.data) == START_LINUX_USB);
}

static void test_card_and_timeout(void)
{
    struct pair p = fresh(NOW);
    struct frame h, q, g;
    hello(&p, &h);
    ready(&p, &q);
    CHECK(rtos_rx(&p.r, NOW, q.data, sizeof q.data, &g) == NONE);
    /* An early RELEASED does not certify a later card operation. */
    CHECK(rtos_local(&p.r, NOW, NOW, RELEASED, &g) == NONE);
    CHECK(rtos_local(&p.r, NOW, NOW, REQUEST_RNDIS, &g) == NONE);
    CHECK(p.r.choice.owner == UNDECIDED && !p.r.choice.released);
    CHECK(rtos_local(&p.r, NOW, NOW, USE_FILES, &g) == NONE);
    CHECK(p.r.choice.owner == UNDECIDED); /* timeout/error, card still busy */
    CHECK(rtos_local(&p.r, NOW, NOW, RELEASED, &g) == START_FILES);
    CHECK(p.r.choice.owner == FILES);
    CHECK(rtos_rx(&p.r, NOW, q.data, sizeof q.data, &g) == NONE);
    CHECK(rtos_local(&p.r, NOW, NOW, RELEASED, &g) == NONE);
    CHECK(rtos_tick(&p.r, NOW, &h) == NONE);
    CHECK(p.l.choice.state != STARTED);

    /* A rejected local READY cannot bypass the actual transport. */
    p = fresh(NOW);
    CHECK(rtos_local(&p.r, NOW, NOW, LINUX_READY, &g) == NONE);
    CHECK(rtos_local(&p.r, NOW, NOW, REQUEST_RNDIS, &g) == NONE);
    CHECK(rtos_local(&p.r, NOW, NOW, RELEASED, &g) == NONE);
    CHECK(p.r.choice.owner == UNDECIDED && !p.r.choice.ready);
    hello(&p, &h);
    ready(&p, &q);
    CHECK(rtos_rx(&p.r, NOW, q.data, sizeof q.data, &g) == SEND_GRANT);
}

static void test_generations(void)
{
    struct pair p = fresh(NOW), old = fresh(OLD);
    struct frame oh, oq, og, h, q, g;
    CHECK(rtos_tick(&old.r, OLD, &oh) == SEND_HELLO);
    CHECK(linux_rx(&old.l, OLD, oh.data, sizeof oh.data) == NONE);
    CHECK(linux_tick(&old.l, OLD, true, &oq) == SEND_READY);
    CHECK(rtos_local(&old.r, OLD, OLD, REQUEST_RNDIS, &og) == NONE);
    CHECK(rtos_local(&old.r, OLD, OLD, RELEASED, &og) == NONE);
    CHECK(rtos_rx(&old.r, OLD, oq.data, sizeof oq.data, &og) == SEND_GRANT);

    CHECK(linux_rx(&p.l, NOW, oh.data, sizeof oh.data) == NONE);
    CHECK(!p.l.hello && p.l.choice.state != STOPPED);
    CHECK(rtos_local(&p.r, NOW, OLD, REQUEST_RNDIS, &g) == NONE);
    CHECK(!p.r.choice.requested);
    hello(&p, &h);
    CHECK(rtos_rx(&p.r, NOW, oq.data, sizeof oq.data, &g) == NONE);
    CHECK(p.r.choice.boot == NOW && !p.r.choice.ready);
    ready(&p, &q);
    CHECK(linux_rx(&p.l, NOW, og.data, sizeof og.data) == NONE);
    CHECK(p.l.choice.state != STARTED && p.l.choice.state != STOPPED);
    CHECK(rtos_local(&p.r, NOW, NOW, REQUEST_RNDIS, &g) == NONE);
    CHECK(rtos_local(&p.r, NOW, OLD, RELEASED, &g) == NONE);
    CHECK(!p.r.choice.released);
    CHECK(rtos_local(&p.r, NOW, NOW, RELEASED, &g) == NONE);
    CHECK(rtos_rx(&p.r, NOW, q.data, sizeof q.data, &g) == SEND_GRANT);
    CHECK(linux_rx(&p.l, NOW, g.data, sizeof g.data) == START_LINUX_USB);

    /* Invalid frames must not bypass the independent live-generation check. */
    p = fresh(NOW);
    CHECK(rtos_rx(&p.r, 0, h.data, 0, &g) == NONE);
    CHECK(p.r.choice.boot == 0);
    CHECK(rtos_tick(&p.r, NOW, &h) == NONE);
    CHECK(rtos_local(&p.r, NOW, NOW, USE_FILES, &g) == NONE);
    CHECK(rtos_local(&p.r, NOW, NOW, RELEASED, &g) == NONE);
    CHECK(p.r.choice.owner == UNDECIDED);
    CHECK(linux_rx(&p.l, OLD, h.data, 0) == NONE);
    CHECK(p.l.choice.state == STOPPED);
    CHECK(linux_tick(&p.l, NOW, true, &q) == NONE);
    CHECK(linux_rx(&p.l, NOW, g.data, sizeof g.data) == NONE);
    CHECK(p.l.choice.state == STOPPED);

    /* A snapshot from the old boot is not a fresh full reset. */
    old = fresh(OLD);
    CHECK(rtos_tick(&old.r, NOW, &h) == NONE);
    CHECK(old.r.choice.boot == 0);
    CHECK(rtos_tick(&old.r, OLD, &h) == NONE);
    CHECK(linux_tick(&old.l, NOW, true, &q) == NONE);
    CHECK(old.l.choice.state == STOPPED);
    CHECK(linux_tick(&old.l, OLD, true, &q) == NONE);
}

static void test_partial_reset_with_grant_in_flight(void)
{
    struct pair p = fresh(NOW);
    struct frame h, q, g;
    hello(&p, &h);
    ready(&p, &q);
    CHECK(rtos_local(&p.r, NOW, NOW, REQUEST_RNDIS, &g) == NONE);
    CHECK(rtos_local(&p.r, NOW, NOW, RELEASED, &g) == NONE);
    CHECK(rtos_rx(&p.r, NOW, q.data, sizeof q.data, &g) == SEND_GRANT);

    /* A surviving Linux may still act on the old decision. */
    struct rtos_link restarted = {0};
    CHECK(rtos_local(&restarted, NOW, NOW, USE_FILES, NULL) == NONE);
    CHECK(rtos_local(&restarted, NOW, NOW, RELEASED, NULL) == NONE);
    CHECK(restarted.choice.owner == UNDECIDED);
    CHECK(linux_rx(&p.l, NOW, g.data, sizeof g.data) == START_LINUX_USB);

    /* Conversely, a fresh receiver cannot adopt the ID from the old HELLO. */
    struct linux_link receiver = {0};
    CHECK(linux_rx(&receiver, NOW, h.data, sizeof h.data) == NONE);
    CHECK(linux_tick(&receiver, NOW, true, &q) == NONE);
    CHECK(linux_rx(&receiver, NOW, g.data, sizeof g.data) == NONE);
    CHECK(receiver.choice.state == STOPPED);
    CHECK(rtos_local(&p.r, NOW, NOW, USE_FILES, NULL) == NONE);
    CHECK(p.r.choice.owner == LINUX_USB);
}

/* A boot counter that only changes on reset cannot detect rollback within
 * the same boot. Model the saved participants, not a second reset. */
static void test_same_boot_restore(void)
{
    struct pair p = fresh(NOW);
    struct frame h, q, g;
    hello(&p, &h);
    ready(&p, &q);
    CHECK(rtos_local(&p.r, NOW, NOW, REQUEST_RNDIS, NULL) == NONE);
    CHECK(rtos_local(&p.r, NOW, NOW, RELEASED, NULL) == NONE);
    const struct pair saved = p; /* waiting for READY; Linux already prepared */
    CHECK(rtos_rx(&p.r, NOW, q.data, sizeof q.data, &g) == SEND_GRANT);

    /* Negative control: restoring the arbiter also undoes a local stop.
     * The grant is already in transit, outside the restored state. */
    struct rtos_link restored = p.r;
    CHECK(rtos_tick(&restored, 0, &h) == NONE && !restored.choice.boot);
    restored = saved.r;
    CHECK(rtos_local(&restored, NOW, NOW, USE_FILES, NULL) == START_FILES);
    CHECK(linux_rx(&p.l, NOW, g.data, sizeof g.data) == START_LINUX_USB);

    /* Independently, rolling just Linux back can repeat the start. */
    CHECK(linux_rx(&p.l, NOW, g.data, sizeof g.data) == NONE);
    struct linux_link receiver = saved.l;
    CHECK(linux_rx(&receiver, NOW, g.data, sizeof g.data) == START_LINUX_USB);

    /* An external veto must still hold at the first event AFTER restore. */
    restored = saved.r;
    receiver = saved.l;
    CHECK(rtos_local(&restored, 0, NOW, USE_FILES, NULL) == NONE);
    CHECK(linux_rx(&receiver, 0, g.data, sizeof g.data) == NONE);
    CHECK(rtos_local(&restored, NOW, NOW, USE_FILES, NULL) == NONE);
    CHECK(linux_rx(&receiver, NOW, g.data, sizeof g.data) == NONE);
    CHECK(!restored.choice.boot && receiver.choice.state == STOPPED);
}

int main(void)
{
    test_order(false);
    test_order(true);
    test_loss_and_buffers();
    test_card_and_timeout();
    test_generations();
    test_partial_reset_with_grant_in_flight();
    test_same_boot_restore();
    printf("PASS: %u checks\n", checks);
    return 0;
}
