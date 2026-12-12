/* Offline model paired through an injected 16-byte RPMsg transport.
 * Build: cc -std=c11 -fPIC -shared -o pair.so test-rpmsg-pair.c \
 *          boot-link.c boot-choice.c boot-drain.c
 * Card reports and live below are model inputs, not hardware evidence.
 */
#include "boot-drain.h"
#include <string.h>

#define BOOT UINT64_C(0x200000007)
#define OTHER UINT64_C(0x100000007)
#define CHECK(x) do { if (!(x)) return __LINE__; } while (0)

typedef int (*transfer_fn)(int, int, const uint8_t *, uint8_t *);
/* Shared with the ctypes adapter in test-rpmsg-pair.py. */
enum direction { TO_LINUX, TO_RTOS };
enum fault { DELIVER, NO_BUFFER, DROP };
enum scenario {
    READY_FIRST, RELEASE_FIRST, TX_EXHAUSTED, LOST_GRANT, TIMEOUT_BUSY, STALE_GRANT,
    BIND_TIMEOUT, BIND_LOST_BOOT
};

/* Stateful entry points for the separate cold schedule.  Policy gates and
 * scheduling remain in the harness; these call the same unmodified model. */
static struct rtos_link cold_r;
static struct linux_link cold_l;
static struct drain cold_card;
static uint64_t cold_origin;
void cold_init(uint64_t boot)
{
    memset(&cold_r, 0, sizeof cold_r);
    memset(&cold_l, 0, sizeof cold_l);
    memset(&cold_card, 0, sizeof cold_card);
    cold_r.choice.boot = cold_l.choice.boot = cold_origin = boot;
}
int cold_local(uint64_t live, int event, struct frame *out)
{
    if (event == RELEASED)
        return NONE; /* Only a matched flush report can release this card. */
    return rtos_local(&cold_r, live, cold_origin, (enum boot_event)event, out);
}
int cold_begin(uint64_t live, uint64_t batch)
{
    return drain_begin(&cold_card, &cold_r, live, batch);
}
int cold_report(uint64_t live, uint64_t origin, uint64_t batch, int report,
                const struct flush_result *flush, struct frame *out)
{
    return drain_report(&cold_card, &cold_r, live, origin, batch,
                        (enum drain_report)report, flush, out);
}
int cold_phase(void) { return cold_card.phase; }
int cold_rtick(uint64_t live, struct frame *out)
{
    return rtos_tick(&cold_r, live, out);
}
int cold_ltick(uint64_t live, struct frame *out)
{
    return linux_tick(&cold_l, live, true, out);
}
int cold_rrx(uint64_t live, const struct frame *in, struct frame *out)
{
    return rtos_rx(&cold_r, live, in->data, sizeof in->data, out);
}
int cold_lrx(uint64_t live, const struct frame *in)
{
    return linux_rx(&cold_l, live, in->data, sizeof in->data);
}
int cold_owner(void) { return cold_r.choice.owner; }
uint64_t cold_rboot(void) { return cold_r.choice.boot; }
int cold_lstate(void) { return cold_l.choice.state; }

/* A failed attempt still supplies the actual model-generated TX payload.
 * Only the successful callback's RX bytes may be fed to the other model.
 */
static int send_frame(transfer_fn transfer, int direction, int fault,
                      const struct frame *tx, struct frame *rx)
{
    int result = transfer(direction, fault, tx->data, rx->data);
    if (result != fault)
        return 0;
    return fault != DELIVER || memcmp(tx->data, rx->data, sizeof tx->data) == 0;
}

int run_pair(int scenario, transfer_fn transfer)
{
    struct rtos_link r = { .choice = { .boot = BOOT } };
    struct linux_link l = { .choice = { .boot = BOOT } };
    struct frame tx, rx, ready, grant;

    if (scenario < READY_FIRST || scenario > BIND_LOST_BOOT)
        return -1;
    CHECK(transfer != NULL);
    CHECK(linux_tick(&l, BOOT, true, &tx) == NONE);

    if (scenario == BIND_TIMEOUT || scenario == BIND_LOST_BOOT) {
        /* The emulated bind worker is stopped at ThreadX wait. Model the
         * timer and card completion on an independent execution path. */
        uint64_t live = scenario == BIND_TIMEOUT ? BOOT : 0;
        CHECK(rtos_local(&r, BOOT, BOOT, REQUEST_RNDIS, &tx) == NONE);
        CHECK(rtos_tick(&r, BOOT, NULL) == NONE && !r.hello_sent);
        CHECK(rtos_local(&r, live, BOOT, USE_FILES, &tx) == NONE);
        CHECK(r.choice.owner == UNDECIDED);
        enum action result = rtos_local(&r, live, BOOT, RELEASED, &tx);
        if (live) {
            CHECK(result == START_FILES && r.choice.owner == FILES);
        } else {
            CHECK(result == NONE && r.choice.owner == UNDECIDED && !r.choice.boot);
        }
        CHECK(rtos_tick(&r, BOOT, &tx) == NONE && !r.hello_sent);
        CHECK(rtos_local(&r, BOOT, BOOT, RELEASED, &tx) == NONE);
        return 0;
    }

    if (scenario == TX_EXHAUSTED) {
        CHECK(rtos_tick(&r, BOOT, NULL) == NONE);
        CHECK(rtos_tick(&r, BOOT, &tx) == SEND_HELLO);
        CHECK(send_frame(transfer, TO_LINUX, NO_BUFFER, &tx, &rx));
        CHECK(!l.hello);
    }
    CHECK(rtos_tick(&r, BOOT, &tx) == SEND_HELLO);
    CHECK(send_frame(transfer, TO_LINUX, DELIVER, &tx, &rx));
    CHECK(linux_rx(&l, BOOT, rx.data, sizeof rx.data) == NONE);
    CHECK(l.hello);

    if (scenario == TX_EXHAUSTED) {
        CHECK(linux_tick(&l, BOOT, true, NULL) == NONE);
        CHECK(l.choice.state == WAITING);
        CHECK(linux_tick(&l, BOOT, true, &tx) == SEND_READY);
        CHECK(send_frame(transfer, TO_RTOS, NO_BUFFER, &tx, &rx));
        CHECK(!r.choice.ready);
    }

    if (scenario == READY_FIRST) {
        CHECK(linux_tick(&l, BOOT, true, &tx) == SEND_READY);
        CHECK(send_frame(transfer, TO_RTOS, DELIVER, &tx, &rx));
        CHECK(rtos_rx(&r, BOOT, rx.data, sizeof rx.data, &grant) == NONE);
        CHECK(r.choice.ready && r.choice.owner == UNDECIDED);
        CHECK(rtos_local(&r, BOOT, BOOT, REQUEST_RNDIS, &grant) == NONE);
        CHECK(rtos_local(&r, BOOT, BOOT, RELEASED, &grant) == SEND_GRANT);
    } else {
        CHECK(rtos_local(&r, BOOT, BOOT, REQUEST_RNDIS, &grant) == NONE);
        if (scenario == TIMEOUT_BUSY) {
            CHECK(rtos_local(&r, BOOT, BOOT, USE_FILES, &grant) == NONE);
            CHECK(r.choice.owner == UNDECIDED && !r.choice.released);
            CHECK(linux_tick(&l, BOOT, true, &tx) == SEND_READY);
            CHECK(send_frame(transfer, TO_RTOS, DELIVER, &tx, &rx));
            CHECK(rtos_rx(&r, BOOT, rx.data, sizeof rx.data, &grant) == NONE);
            CHECK(r.choice.owner == UNDECIDED);
            CHECK(rtos_local(&r, BOOT, BOOT, RELEASED, &grant) == START_FILES);
            CHECK(rtos_rx(&r, BOOT, rx.data, sizeof rx.data, &grant) == NONE);
            CHECK(rtos_local(&r, BOOT, BOOT, RELEASED, &grant) == NONE);
            CHECK(r.choice.owner == FILES && l.choice.state != STARTED);
            return 0;
        }
        CHECK(rtos_local(&r, BOOT, BOOT, RELEASED, &grant) == NONE);
        CHECK(r.choice.owner == UNDECIDED);
        CHECK(linux_tick(&l, BOOT, true, &tx) == SEND_READY);
        CHECK(send_frame(transfer, TO_RTOS, DELIVER, &tx, &ready));
        CHECK(rtos_rx(&r, BOOT, ready.data, sizeof ready.data, &grant) == SEND_GRANT);
    }
    CHECK(r.choice.owner == LINUX_USB && r.choice.released);

    if (scenario == TX_EXHAUSTED || scenario == LOST_GRANT) {
        /* Commit preceded the attempted publication, even on failure. */
        int fault = scenario == TX_EXHAUSTED ? NO_BUFFER : DROP;
        CHECK(send_frame(transfer, TO_LINUX, fault, &grant, &rx));
        CHECK(rtos_local(&r, BOOT, BOOT, USE_FILES, &tx) == NONE);
        CHECK(r.choice.owner == LINUX_USB && l.choice.state == PREPARED);
        CHECK(linux_tick(&l, BOOT, true, &tx) == SEND_READY);
        CHECK(send_frame(transfer, TO_RTOS, DELIVER, &tx, &ready));
        CHECK(rtos_rx(&r, BOOT, ready.data, sizeof ready.data, &grant) == SEND_GRANT);
    }
    CHECK(send_frame(transfer, TO_LINUX, DELIVER, &grant, &rx));
    if (scenario == STALE_GRANT) {
        /* Delayed delivered bytes, with continuity independently lost. */
        CHECK(linux_rx(&l, OTHER, rx.data, sizeof rx.data) == NONE);
        CHECK(l.choice.state == STOPPED);
        CHECK(linux_rx(&l, BOOT, rx.data, sizeof rx.data) == NONE);
        CHECK(linux_tick(&l, BOOT, true, &tx) == NONE);
        CHECK(rtos_local(&r, OTHER, OTHER, USE_FILES, &tx) == NONE);
        CHECK(rtos_local(&r, BOOT, BOOT, USE_FILES, &tx) == NONE);
        CHECK(r.choice.owner == LINUX_USB && r.choice.boot == 0);
        return 0;
    }
    CHECK(linux_rx(&l, BOOT, rx.data, sizeof rx.data) == START_LINUX_USB);
    CHECK(linux_rx(&l, BOOT, rx.data, sizeof rx.data) == NONE);
    CHECK(linux_tick(&l, BOOT, true, &tx) == NONE);
    CHECK(rtos_local(&r, BOOT, BOOT, USE_FILES, &tx) == NONE);
    CHECK(r.choice.owner == LINUX_USB && l.choice.state == STARTED);
    return 0;
}
