/* Offline handoff/fencing contract; acknowledgements are mock inputs only. */
#ifndef YI_SESSION_FENCE_H
#define YI_SESSION_FENCE_H

#include "session-mode.h"

#include <stdint.h>

enum session_release_part {
    SESSION_RELEASE_BACKEND_STOP = 1u << 0,
    SESSION_RELEASE_BUFFER_FREE = 1u << 1,
    SESSION_RELEASE_DATA_DRAIN = 1u << 2,
    SESSION_RELEASE_IRQ_HANDOFF = 1u << 3,
    SESSION_RELEASE_PHY_HANDOFF = 1u << 4,
    SESSION_RELEASE_UDC_DETACH = 1u << 5
};

#define SESSION_RELEASE_ALL ((1u << 6) - 1u)

enum session_usb_event {
    SESSION_USB_CONNECT,
    SESSION_USB_CONFIGURE
};

struct session_fence {
    uint32_t generation;
    enum session_mode owner;
    enum session_mode target;
    enum session_mode candidate;
    uint32_t release_parts;
    int transition_pending;
    int released;
    int activation_pending_ack;
    int owner_acknowledged;
};

struct session_fence_ops {
    void *context;
    /* Preflight must be side-effect-free and confirm no competing owner. */
    int (*preflight)(void *context, enum session_mode target);
    /* True means exclusive activation completed and is independently confirmed. */
    int (*activate_exclusive)(void *context, enum session_mode target);
    /* Called only for events admitted by the fence. */
    void (*deliver_usb_event)(void *context, enum session_usb_event event);
};

/* Initial owner is an explicit model input, not an observed hardware signal. */
int session_fence_init(struct session_fence *fence, uint32_t generation,
                       enum session_mode model_owner);

/* Reset and timeout invalidate the mode; neither synthesizes an acknowledgement. */
int session_fence_reset(struct session_fence *fence, uint32_t new_generation);
void session_fence_timeout(struct session_fence *fence);

/* Manual intent starts a new generation and closes the USB event gate. */
int session_fence_begin_manual(struct session_fence *fence,
                               enum session_mode target);
int session_fence_confirm_release_part(struct session_fence *fence,
                                       uint32_t generation,
                                       enum session_release_part part);
int session_fence_confirm_released(struct session_fence *fence,
                                   uint32_t generation);
int session_fence_activate(struct session_fence *fence,
                           const struct session_fence_ops *ops);
int session_fence_ack_new_owner(struct session_fence *fence,
                                uint32_t generation,
                                enum session_mode owner);

/* The origin generation must be captured when the event is enqueued. */
int session_fence_route_usb_event(struct session_fence *fence,
                                  uint32_t origin_generation,
                                  enum session_usb_event event,
                                  const struct session_fence_ops *ops);

#endif
