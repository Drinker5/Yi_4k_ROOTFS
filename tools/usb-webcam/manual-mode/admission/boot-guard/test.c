#include "boot-guard.h"
#include <assert.h>
#include <stddef.h>

struct fixture { int redraws; int idle; int event; };
static int place(void *p, admission *a) { return p && a; }
static int idle(void *p) { return ((struct fixture *)p)->idle; }
static int ready(void *p) { return p != NULL; }
static int fresh(void *p, const void *e) { return e == &((struct fixture *)p)->event; }
static int enqueue(void *p, const void *e) { return fresh(p,e) ? 0 : 1; }
static int success(void *p, int rc) { (void)p; return rc==0; }
static void redraw(void *p) { ++((struct fixture *)p)->redraws; }
int main(void)
{
    boot_guard early_msc=BOOT_GUARD_INITIALIZER, early_connect=BOOT_GUARD_INITIALIZER;
    boot_guard late=BOOT_GUARD_INITIALIZER, normal=BOOT_GUARD_INITIALIZER;
    boot_guard unknown=BOOT_GUARD_INITIALIZER, uncertain=BOOT_GUARD_INITIALIZER;
    boot_guard duplicate=BOOT_GUARD_INITIALIZER, in_flight=BOOT_GUARD_INITIALIZER;
    boot_guard missing=BOOT_GUARD_INITIALIZER, incomplete=BOOT_GUARD_INITIALIZER;
    boot_guard missing_ordinary=BOOT_GUARD_INITIALIZER, stale=BOOT_GUARD_INITIALIZER;
    admission state;
    struct stock_adapter a;
    struct fixture f = {0, 1, 0};
    struct stock_ops ops = {&f,place,idle,ready,fresh,enqueue,success,redraw};
    int rc=-1;

    boot_guard_observe_msc(&early_msc);
    assert(!boot_guard_start(&early_msc,BOOT_GUARD_COVERAGE_REQUIRED));
    assert(!boot_guard_may_init(&early_msc,1));
    assert(!boot_guard_observe_connect(&early_connect));
    assert(!boot_guard_start(&early_connect,BOOT_GUARD_COVERAGE_REQUIRED));
    assert(!boot_guard_may_init(&early_connect,1));
    assert(boot_guard_start(&late,BOOT_GUARD_COVERAGE_REQUIRED));
    boot_guard_observe_msc(&late);
    assert(!boot_guard_may_init(&late,1));
    assert(!boot_guard_start(&late,BOOT_GUARD_COVERAGE_REQUIRED)); /* no reset */
    assert(!boot_guard_start(&unknown,0));
    assert(!boot_guard_start(&unknown,BOOT_GUARD_COVERAGE_REQUIRED));
    assert(!boot_guard_start(&missing,BOOT_GUARD_ORDINARY_BEFORE_EFFECT |
                             BOOT_GUARD_ALL_INGRESS_COVERED));
    assert(!boot_guard_start(&missing_ordinary,BOOT_GUARD_INDEPENDENT_BEFORE_EFFECT |
                             BOOT_GUARD_ALL_INGRESS_COVERED));
    assert(!boot_guard_start(&incomplete,BOOT_GUARD_ORDINARY_BEFORE_EFFECT |
                             BOOT_GUARD_INDEPENDENT_BEFORE_EFFECT));
    assert(boot_guard_start(&uncertain,BOOT_GUARD_COVERAGE_REQUIRED));
    assert(!boot_guard_menu_uvc(&uncertain,&a,0));
    assert(!boot_guard_may_init(&uncertain,1));
    assert(boot_guard_start(&in_flight,BOOT_GUARD_COVERAGE_REQUIRED));
    assert(boot_guard_observe_connect(&in_flight));
    boot_guard_observe_msc(&in_flight);
    assert(!boot_guard_claim(&in_flight,1));
    assert(boot_guard_start(&duplicate,BOOT_GUARD_COVERAGE_REQUIRED));
    assert(boot_guard_observe_connect(&duplicate));
    assert(!boot_guard_observe_connect(&duplicate));
    assert(!boot_guard_claim(&duplicate,1));
    assert(boot_guard_start(&stale,BOOT_GUARD_COVERAGE_REQUIRED));
    assert(boot_guard_observe_connect(&stale));
    assert(!boot_guard_claim(&stale,0));
    assert(!boot_guard_claim(&stale,1));

    assert(boot_guard_start(&normal,BOOT_GUARD_COVERAGE_REQUIRED));
    assert(boot_guard_may_init(&normal,1));
    assert(stock_adapter_init(&a,&state,&ops));
    assert(boot_guard_menu_uvc(&normal,&a,1) && f.redraws==1);
    assert(boot_guard_observe_connect(&normal));
    assert(!boot_guard_may_init(&normal,1));
    assert(!boot_guard_menu_uvc(&normal,&a,1));
    /* A rejected late choice invalidates the guard; start a fresh test object. */
    {
        boot_guard fresh_boot=BOOT_GUARD_INITIALIZER;
        admission fresh_state;
        struct stock_adapter fresh_adapter;
        assert(boot_guard_start(&fresh_boot,BOOT_GUARD_COVERAGE_REQUIRED));
        assert(stock_adapter_init(&fresh_adapter,&fresh_state,&ops));
        assert(boot_guard_menu_uvc(&fresh_boot,&fresh_adapter,1));
        assert(boot_guard_observe_connect(&fresh_boot));
        assert(stock_adapter_connect_produce(&fresh_adapter,&f.event,&rc) && rc==0);
        assert(boot_guard_claim(&fresh_boot,1));
        assert(stock_adapter_connect_consume(&fresh_adapter,&f.event)==ADMISSION_UVC);
        assert(!boot_guard_claim(&fresh_boot,1));
    }
    return 0;
}
