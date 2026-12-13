#include "session-fence.h"

static int valid_mode(enum session_mode mode)
{
    return mode == SESSION_FILES || mode == SESSION_WEBCAM;
}

int session_fence_init(struct session_fence *fence, uint32_t generation,
                       enum session_mode model_owner)
{
    if (fence == 0 || generation == 0 || !valid_mode(model_owner))
        return 0;
    fence->generation = generation;
    fence->owner = model_owner;
    fence->target = SESSION_UNKNOWN;
    fence->candidate = SESSION_UNKNOWN;
    fence->release_parts = 0;
    fence->transition_pending = 0;
    fence->released = 0;
    fence->activation_pending_ack = 0;
    fence->owner_acknowledged = 1;
    return 1;
}

int session_fence_reset(struct session_fence *fence, uint32_t new_generation)
{
    if (fence == 0 || new_generation == 0 ||
        new_generation == fence->generation)
        return 0;
    fence->generation = new_generation;
    fence->owner = SESSION_UNKNOWN;
    fence->target = SESSION_UNKNOWN;
    fence->candidate = SESSION_UNKNOWN;
    fence->release_parts = 0;
    fence->transition_pending = 0;
    fence->released = 0;
    fence->activation_pending_ack = 0;
    fence->owner_acknowledged = 0;
    return 1;
}

void session_fence_timeout(struct session_fence *fence)
{
    if (fence == 0)
        return;
    /* Never turn timeout into RELEASED or a successful owner acknowledgement. */
    fence->owner = SESSION_UNKNOWN;
    fence->target = SESSION_UNKNOWN;
    fence->candidate = SESSION_UNKNOWN;
    fence->release_parts = 0;
    fence->transition_pending = 0;
    fence->released = 0;
    fence->activation_pending_ack = 0;
    fence->owner_acknowledged = 0;
}

int session_fence_begin_manual(struct session_fence *fence,
                               enum session_mode target)
{
    if (fence == 0 || !valid_mode(target) ||
        fence->owner == SESSION_UNKNOWN || !fence->owner_acknowledged ||
        fence->transition_pending || fence->generation == UINT32_MAX ||
        target == fence->owner)
        return 0;
    fence->generation++;
    fence->target = target;
    fence->candidate = SESSION_UNKNOWN;
    fence->release_parts = 0;
    fence->transition_pending = 1;
    fence->released = 0;
    fence->activation_pending_ack = 0;
    fence->owner_acknowledged = 0;
    return 1;
}

int session_fence_confirm_release_part(struct session_fence *fence,
                                       uint32_t generation,
                                       enum session_release_part part)
{
    uint32_t bit = (uint32_t)part;
    if (fence == 0 || !fence->transition_pending || fence->released ||
        generation != fence->generation || bit == 0 ||
        (bit & (bit - 1u)) != 0 || (bit & SESSION_RELEASE_ALL) == 0)
        return 0;

    fence->release_parts |= bit;
    /* Any teardown acknowledgement makes the former mode unclaimable. */
    fence->owner = SESSION_UNKNOWN;
    return 1;
}

int session_fence_confirm_released(struct session_fence *fence,
                                   uint32_t generation)
{
    if (fence == 0 || !fence->transition_pending || fence->released ||
        generation != fence->generation ||
        fence->release_parts != SESSION_RELEASE_ALL)
        return 0;
    fence->released = 1;
    fence->owner = SESSION_UNKNOWN;
    return 1;
}

int session_fence_activate(struct session_fence *fence,
                           const struct session_fence_ops *ops)
{
    if (fence == 0 || ops == 0 || ops->preflight == 0 ||
        ops->activate_exclusive == 0 || !fence->transition_pending ||
        !fence->released || fence->activation_pending_ack ||
        fence->owner != SESSION_UNKNOWN)
        return 0;

    if (!ops->preflight(ops->context, fence->target))
        return 0;
    if (!ops->activate_exclusive(ops->context, fence->target))
        return 0;

    fence->candidate = fence->target;
    fence->activation_pending_ack = 1;
    return 1;
}

int session_fence_ack_new_owner(struct session_fence *fence,
                                uint32_t generation,
                                enum session_mode owner)
{
    if (fence == 0 || !fence->transition_pending || !fence->released ||
        !fence->activation_pending_ack || generation != fence->generation ||
        owner != fence->candidate || owner != fence->target)
        return 0;
    fence->owner = owner;
    fence->owner_acknowledged = 1;
    fence->transition_pending = 0;
    fence->released = 0;
    fence->release_parts = 0;
    fence->activation_pending_ack = 0;
    fence->target = SESSION_UNKNOWN;
    fence->candidate = SESSION_UNKNOWN;
    return 1;
}

int session_fence_route_usb_event(struct session_fence *fence,
                                  uint32_t origin_generation,
                                  enum session_usb_event event,
                                  const struct session_fence_ops *ops)
{
    if (fence == 0 || ops == 0 || ops->deliver_usb_event == 0 ||
        (event != SESSION_USB_CONNECT && event != SESSION_USB_CONFIGURE) ||
        origin_generation != fence->generation ||
        fence->transition_pending || !fence->owner_acknowledged ||
        fence->owner == SESSION_UNKNOWN)
        return 0;
    ops->deliver_usb_event(ops->context, event);
    return 1;
}
