#ifndef YI_BOOT_GUARD_H
#define YI_BOOT_GUARD_H

#include <stdatomic.h>
#include <stdint.h>
#include "../stock-adapter/adapter.h"

/* Cold-boot storage only: initialized before either observed entry can run.
 * Never copy, clear, reinitialize or reconstruct this object at UI init. */
typedef struct { _Alignas(4) _Atomic uint32_t bits; } boot_guard;
#define BOOT_GUARD_INITIALIZER { ATOMIC_VAR_INIT(0) }

/* All calls, the adapter's corresponding calls, and any stock class/backend
 * startup must be serialized by a verified external platform mechanism.
 * This object is NOT that mechanism and is NOT a production hook. */
enum {
    BOOT_GUARD_ORDINARY_BEFORE_EFFECT = 1u,
    BOOT_GUARD_INDEPENDENT_BEFORE_EFFECT = 2u,
    BOOT_GUARD_ALL_INGRESS_COVERED = 4u,
    BOOT_GUARD_COVERAGE_REQUIRED = 7u
};
/* Bits are attestations, not hook installation or proof from this module. */
int boot_guard_start(boot_guard *, uint32_t proven_coverage);
void boot_guard_observe_msc(boot_guard *);
void boot_guard_invalidate(boot_guard *);
/* Late interface init may query; it must never reset the boot guard. */
int boot_guard_may_init(boot_guard *, int known_idle);
int boot_guard_menu_uvc(boot_guard *, struct stock_adapter *, int known_idle);
/* Call at every CONNECT producer entry, including early ones. A false result
 * denies only the new UVC path, not the original Files event or backend. */
int boot_guard_observe_connect(boot_guard *);
/* Only once for a proven matching fresh event after successful enqueue.
 * If false, never fall through to an unguarded UVC dispatch. */
int boot_guard_claim(boot_guard *, int proven_fresh_delivery);

#endif
