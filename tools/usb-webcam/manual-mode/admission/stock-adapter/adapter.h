#ifndef YI_STOCK_ADAPTER_H
#define YI_STOCK_ADAPTER_H

#include "../admission.h"

/* All callbacks are supplied by the platform; none are stock bindings.
 * The table and adapter must be immutable and safely published after init.
 * All predicates must be authoritative at the call boundary, not cached.
 * delivery_ok must prove this exact first CONNECT was successfully enqueued,
 * even when its consumer runs inside enqueue before enqueue returns.
 */
struct stock_ops {
    void *ctx;
    int (*placement_ready)(void *, admission *);
    int (*menu_idle)(void *);
    int (*producer_ready)(void *);
    int (*delivery_ok)(void *, const void *event);
    int (*enqueue)(void *, const void *event);
    int (*enqueue_succeeded)(void *, int rc);
    void (*redraw_accepted)(void *);
};

struct stock_adapter {
    admission *state;
    struct stock_ops ops;
};

/* Offline only. Caller owns state and guarantees valid writable storage;
 * placement_ready verifies coherence, cores, atomics ABI, boot and idle.
 * Never reinitialize within a session or while events can exist. */
int stock_adapter_init(struct stock_adapter *, admission *, const struct stock_ops *);
int stock_adapter_menu_uvc(struct stock_adapter *);
/* Returns 1 iff enqueue was attempted; writes its unmodified RC to rc_out.
 * A failed attempt or NONE requires the caller to suppress backend dispatch. */
int stock_adapter_connect_produce(struct stock_adapter *, const void *event, int *rc_out);
/* Only the returned mode applies to this event; NONE means unsupported. */
enum admission_mode stock_adapter_connect_consume(struct stock_adapter *, const void *event);

#endif
