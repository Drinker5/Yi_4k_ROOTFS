#include "adapter.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

/*
 * Preparation-only scenario for the stock-adapter boundary.
 *
 * This fixture can check the adapter's one-shot admission contract. It cannot
 * represent host confirmation, USB disconnect/reconnect, or a fresh adapter
 * session: stock-adapter explicitly has no detach/reset lifecycle.
 */
struct fixture {
    struct stock_adapter adapter;
    admission state;
    int placement, idle, ready, fresh, enqueue_rc;
    int event, redraws, backend_calls;
    int claim_inside_enqueue;
    enum admission_mode early_claim;
    unsigned char stock_settings[16];
    unsigned char stock_sector[32];
};

static int placement_ready(void *ctx, admission *state)
{
    struct fixture *f = ctx;
    return state == &f->state && f->placement;
}

static int menu_idle(void *ctx) { return ((struct fixture *)ctx)->idle; }
static int producer_ready(void *ctx) { return ((struct fixture *)ctx)->ready; }
static int delivery_ok(void *ctx, const void *event)
{
    struct fixture *f = ctx;
    return event == &f->event && f->fresh;
}
static int enqueue(void *ctx, const void *event)
{
    struct fixture *f = ctx;
    assert(event == &f->event);
    if (f->claim_inside_enqueue)
        f->early_claim = stock_adapter_connect_consume(&f->adapter, event);
    return f->enqueue_rc;
}
static int enqueue_succeeded(void *ctx, int rc)
{
    (void)ctx;
    return rc == 42;
}
static void redraw(void *ctx) { ++((struct fixture *)ctx)->redraws; }

static void init_fixture(struct fixture *f)
{
    struct stock_ops ops;
    memset(f, 0, sizeof *f);
    f->placement = f->idle = f->ready = f->fresh = 1;
    f->enqueue_rc = 42;
    /* Sentinel snapshots: adapter has no persistence or sector-writing API. */
    memset(f->stock_settings, 0x5a, sizeof f->stock_settings);
    memset(f->stock_sector, 0xa5, sizeof f->stock_sector);
    ops.ctx = f;
    ops.placement_ready = placement_ready;
    ops.menu_idle = menu_idle;
    ops.producer_ready = producer_ready;
    ops.delivery_ok = delivery_ok;
    ops.enqueue = enqueue;
    ops.enqueue_succeeded = enqueue_succeeded;
    ops.redraw_accepted = redraw;
    assert(stock_adapter_init(&f->adapter, &f->state, &ops));
}

static void accepted_one_shot_choice(void)
{
    struct fixture f;
    unsigned char settings_before[sizeof f.stock_settings];
    unsigned char sector_before[sizeof f.stock_sector];
    int rc = -999;
    init_fixture(&f);
    memcpy(settings_before, f.stock_settings, sizeof settings_before);
    memcpy(sector_before, f.stock_sector, sizeof sector_before);

    /* Files is the default until explicit menu acceptance. */
    assert(stock_adapter_menu_uvc(&f.adapter));
    assert(f.redraws == 1);
    assert(stock_adapter_connect_produce(&f.adapter, &f.event, &rc));
    assert(rc == 42);
    assert(stock_adapter_connect_consume(&f.adapter, &f.event) == ADMISSION_UVC);
    /* A repeated claim must not dispatch another backend. */
    assert(stock_adapter_connect_consume(&f.adapter, &f.event) == ADMISSION_NONE);
    assert(memcmp(settings_before, f.stock_settings, sizeof settings_before) == 0);
    assert(memcmp(sector_before, f.stock_sector, sizeof sector_before) == 0);
}

static void failed_enqueue_and_stale_delivery(void)
{
    struct fixture f;
    int rc = 123;
    init_fixture(&f);
    assert(stock_adapter_menu_uvc(&f.adapter));
    f.enqueue_rc = -7;
    assert(stock_adapter_connect_produce(&f.adapter, &f.event, &rc));
    assert(rc == -7); /* Unmodified stock enqueue result is observable. */
    assert(stock_adapter_connect_consume(&f.adapter, &f.event) == ADMISSION_NONE);

    init_fixture(&f);
    assert(stock_adapter_connect_produce(&f.adapter, &f.event, &rc));
    f.fresh = 0; /* Negative control: stale/non-current delivery is rejected. */
    assert(stock_adapter_connect_consume(&f.adapter, &f.event) == ADMISSION_NONE);
    f.fresh = 1;
    assert(stock_adapter_connect_consume(&f.adapter, &f.event) == ADMISSION_NONE);
}

static void negative_control_early_claim_then_enqueue_failure(void)
{
    struct fixture f;
    int rc = 123;
    init_fixture(&f);
    assert(stock_adapter_menu_uvc(&f.adapter));
    f.claim_inside_enqueue = 1;
    f.enqueue_rc = -7;

    /*
     * Deliberately contradictory fixture: delivery_ok says this is fresh and
     * matching before enqueue has returned, but enqueue then reports failure.
     * The UVC decision already escaped to the consumer; finish(false) cannot
     * revoke it. This is an unsafe negative control, never a successful path.
     */
    assert(stock_adapter_connect_produce(&f.adapter, &f.event, &rc));
    assert(rc == -7);
    assert(f.early_claim == ADMISSION_UVC);
    assert(stock_adapter_connect_consume(&f.adapter, &f.event) == ADMISSION_NONE);
}

static void unsupported_lifecycle_boundary(void)
{
    struct fixture f;
    int rc = 0;
    init_fixture(&f);
    /* After the one covered CONNECT, this API cannot model reconnect→Files. */
    assert(stock_adapter_connect_produce(&f.adapter, &f.event, &rc));
    assert(stock_adapter_connect_consume(&f.adapter, &f.event) == ADMISSION_FILES);
    assert(!stock_adapter_connect_produce(&f.adapter, &f.event, &rc));
}

int main(void)
{
    accepted_one_shot_choice();
    failed_enqueue_and_stale_delivery();
    negative_control_early_claim_then_enqueue_failure();
    unsupported_lifecycle_boundary();
    puts("SUPPORTED: one-shot model assertions completed");
    puts("UNSUPPORTED: host confirmation/refusal, disconnect, next-session "
         "CONNECT without renewed consent, and native stock persistence/sector");
    puts("NEGATIVE CONTROL ONLY: claim inside enqueue escapes before "
         "finish(false); this is not a safe PASS");
    return 0;
}
