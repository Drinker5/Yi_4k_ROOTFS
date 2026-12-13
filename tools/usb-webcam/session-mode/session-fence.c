#include "session-fence.h"

#include <limits.h>

static int valid_mode(enum session_mode mode)
{
    return mode == SESSION_FILES || mode == SESSION_WEBCAM;
}

static int token_matches(const struct session_fence *fence,
                         struct session_token token)
{
    return token.session_id == fence->session_id &&
           token.attempt == fence->attempt;
}

static void invalidate_attempt(struct session_fence *fence)
{
    if (fence->attempt == UINT64_MAX) {
        fence->poisoned = 1;
    } else {
        fence->attempt++;
    }
    fence->owner = SESSION_UNKNOWN;
    fence->target = SESSION_UNKNOWN;
    fence->candidate = SESSION_UNKNOWN;
    fence->release_parts = 0;
    fence->transition_pending = 0;
    fence->released = 0;
    fence->activation_failed = 0;
    fence->activation_pending_ack = 0;
    fence->owner_acknowledged = 0;
}

int session_fence_init(struct session_fence *fence, uint64_t session_id,
                       enum session_mode model_owner)
{
    if (fence == 0)
        return 0;
    if (session_id == 0 || !valid_mode(model_owner) || fence->poisoned ||
        (fence->identity_seen && session_id <= fence->identity_high_water)) {
        invalidate_attempt(fence);
        return 0;
    }

    fence->identity_high_water = session_id;
    fence->session_id = session_id;
    fence->attempt = 0;
    fence->owner = model_owner;
    fence->target = SESSION_UNKNOWN;
    fence->candidate = SESSION_UNKNOWN;
    fence->release_parts = 0;
    fence->transition_pending = 0;
    fence->released = 0;
    fence->activation_failed = 0;
    fence->activation_pending_ack = 0;
    fence->owner_acknowledged = 1;
    fence->identity_seen = 1;
    return 1;
}

int session_fence_reset(struct session_fence *fence)
{
    if (fence == 0 || !fence->identity_seen)
        return 0;
    invalidate_attempt(fence);
    return !fence->poisoned;
}

void session_fence_timeout(struct session_fence *fence)
{
    if (fence != 0 && fence->identity_seen)
        invalidate_attempt(fence);
}

struct session_token session_fence_current_token(
    const struct session_fence *fence)
{
    struct session_token token = { 0, 0 };
    if (fence != 0 && fence->identity_seen) {
        token.session_id = fence->session_id;
        token.attempt = fence->attempt;
    }
    return token;
}

int session_fence_begin_manual(struct session_fence *fence,
                               enum session_mode target)
{
    if (fence == 0 || fence->poisoned || !fence->identity_seen ||
        !valid_mode(target) || fence->owner == SESSION_UNKNOWN ||
        !fence->owner_acknowledged || fence->transition_pending ||
        fence->attempt == UINT64_MAX || target == fence->owner)
        return 0;
    fence->attempt++;
    fence->target = target;
    fence->candidate = SESSION_UNKNOWN;
    fence->release_parts = 0;
    fence->transition_pending = 1;
    fence->released = 0;
    fence->activation_failed = 0;
    fence->activation_pending_ack = 0;
    fence->owner_acknowledged = 0;
    return 1;
}

int session_fence_retry_manual(struct session_fence *fence)
{
    if (fence == 0 || fence->poisoned || !fence->identity_seen ||
        !fence->transition_pending || !fence->released ||
        !fence->activation_failed || fence->attempt == UINT64_MAX)
        return 0;
    fence->attempt++;
    fence->candidate = SESSION_UNKNOWN;
    fence->release_parts = 0;
    fence->released = 0;
    fence->activation_failed = 0;
    fence->activation_pending_ack = 0;
    fence->owner = SESSION_UNKNOWN;
    fence->owner_acknowledged = 0;
    return 1;
}

int session_fence_confirm_release_part(struct session_fence *fence,
                                       struct session_token token,
                                       enum session_release_part part)
{
    uint32_t bit = (uint32_t)part;
    if (fence == 0 || fence->poisoned || !fence->transition_pending ||
        fence->released || !token_matches(fence, token) || bit == 0 ||
        (bit & (bit - 1u)) != 0 || (bit & SESSION_RELEASE_ALL) == 0)
        return 0;

    fence->release_parts |= bit;
    /* Any teardown acknowledgement makes the former mode unclaimable. */
    fence->owner = SESSION_UNKNOWN;
    return 1;
}

int session_fence_confirm_released(struct session_fence *fence,
                                   struct session_token token)
{
    if (fence == 0 || fence->poisoned || !fence->transition_pending ||
        fence->released || !token_matches(fence, token) ||
        fence->release_parts != SESSION_RELEASE_ALL)
        return 0;
    fence->released = 1;
    fence->owner = SESSION_UNKNOWN;
    return 1;
}

int session_fence_activate(struct session_fence *fence,
                           const struct session_fence_ops *ops)
{
    if (fence == 0 || fence->poisoned || ops == 0 ||
        ops->preflight == 0 || ops->activate_exclusive == 0 ||
        !fence->transition_pending || !fence->released ||
        fence->activation_pending_ack || fence->activation_failed ||
        fence->owner != SESSION_UNKNOWN)
        return 0;

    if (!ops->preflight(ops->context, fence->target) ||
        !ops->activate_exclusive(ops->context, fence->target)) {
        fence->activation_failed = 1;
        return 0;
    }

    fence->candidate = fence->target;
    fence->activation_pending_ack = 1;
    return 1;
}

int session_fence_ack_new_owner(struct session_fence *fence,
                                struct session_token token,
                                enum session_mode owner)
{
    if (fence == 0 || fence->poisoned || !fence->transition_pending ||
        !fence->released || !fence->activation_pending_ack ||
        !token_matches(fence, token) || owner != fence->candidate ||
        owner != fence->target)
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
                                  struct session_token origin,
                                  enum session_usb_event event,
                                  const struct session_fence_ops *ops)
{
    if (fence == 0 || fence->poisoned || ops == 0 ||
        ops->deliver_usb_event == 0 ||
        (event != SESSION_USB_CONNECT && event != SESSION_USB_CONFIGURE) ||
        !token_matches(fence, origin) || fence->transition_pending ||
        !fence->owner_acknowledged || fence->owner == SESSION_UNKNOWN)
        return 0;
    ops->deliver_usb_event(ops->context, event);
    return 1;
}
