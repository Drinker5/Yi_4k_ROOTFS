#include "adapter.h"
#include <stddef.h>
#include <stdint.h>

int stock_adapter_init(struct stock_adapter *a, admission *state,
                       const struct stock_ops *ops)
{
    if (!a) return 0;
    a->state = NULL;
    if (!state || (uintptr_t)state % _Alignof(admission) || !ops ||
        !ops->placement_ready || !ops->menu_idle || !ops->producer_ready ||
        !ops->delivery_ok || !ops->enqueue || !ops->enqueue_succeeded ||
        !ops->redraw_accepted || !ops->placement_ready(ops->ctx, state))
        return 0;
    if (!admission_init(state, 1)) return 0;
    a->ops = *ops;
    a->state = state;
    return 1;
}

int stock_adapter_menu_uvc(struct stock_adapter *a)
{
    if (!a || !a->state ||
        !admission_arm_uvc(a->state, a->ops.menu_idle(a->ops.ctx)))
        return 0;
    a->ops.redraw_accepted(a->ops.ctx);
    return 1;
}

int stock_adapter_connect_produce(struct stock_adapter *a, const void *event,
                                  int *rc_out)
{
    int rc;
    if (!a || !a->state || !event || !rc_out) return 0;
    if (admission_connect_begin(a->state, a->ops.producer_ready(a->ops.ctx))
        == ADMISSION_NONE) return 0;
    rc = a->ops.enqueue(a->ops.ctx, event);
    *rc_out = rc;
    (void)admission_connect_finish(a->state,
                                   a->ops.enqueue_succeeded(a->ops.ctx, rc));
    return 1;
}

enum admission_mode stock_adapter_connect_consume(struct stock_adapter *a,
                                                   const void *event)
{
    if (!a || !a->state) return ADMISSION_NONE;
    return admission_claim(a->state,
                           event && a->ops.delivery_ok(a->ops.ctx, event));
}
