#include "boot-guard.h"

enum { TRACKING=1u, CONNECT=2u, MSC=4u, FAILED=8u, CLAIMED=16u };

void boot_guard_invalidate(boot_guard *g)
{
    if (g) atomic_fetch_or_explicit(&g->bits, FAILED, memory_order_acq_rel);
}

int boot_guard_start(boot_guard *g, uint32_t proven_coverage)
{
    uint32_t expected = 0;
    if (!g) return 0;
    if ((proven_coverage & BOOT_GUARD_COVERAGE_REQUIRED) !=
            BOOT_GUARD_COVERAGE_REQUIRED || !atomic_is_lock_free(&g->bits)) {
        boot_guard_invalidate(g);
        return 0;
    }
    return atomic_compare_exchange_strong_explicit(&g->bits, &expected, TRACKING,
                                                   memory_order_acq_rel,
                                                   memory_order_acquire);
}

void boot_guard_observe_msc(boot_guard *g)
{
    if (g) atomic_fetch_or_explicit(&g->bits, MSC, memory_order_acq_rel);
}

int boot_guard_may_init(boot_guard *g, int known_idle)
{
    if (!known_idle) boot_guard_invalidate(g);
    return g && known_idle &&
           atomic_load_explicit(&g->bits, memory_order_acquire) == TRACKING;
}

int boot_guard_menu_uvc(boot_guard *g, struct stock_adapter *a, int known_idle)
{
    if (!g || !boot_guard_may_init(g, known_idle)) {
        boot_guard_invalidate(g);
        return 0;
    }
    return stock_adapter_menu_uvc(a);
}

int boot_guard_observe_connect(boot_guard *g)
{
    uint32_t expected = TRACKING;
    if (!g) return 0;
    if (atomic_compare_exchange_strong_explicit(&g->bits, &expected,
            TRACKING | CONNECT, memory_order_acq_rel, memory_order_acquire))
        return 1;
    atomic_fetch_or_explicit(&g->bits, CONNECT | FAILED, memory_order_acq_rel);
    return 0;
}

int boot_guard_claim(boot_guard *g, int proven_fresh_delivery)
{
    uint32_t expected = TRACKING | CONNECT;
    if (!g) return 0;
    if (proven_fresh_delivery &&
        atomic_compare_exchange_strong_explicit(&g->bits, &expected,
            TRACKING | CONNECT | CLAIMED, memory_order_acq_rel,
            memory_order_acquire))
        return 1;
    boot_guard_invalidate(g);
    return 0;
}
