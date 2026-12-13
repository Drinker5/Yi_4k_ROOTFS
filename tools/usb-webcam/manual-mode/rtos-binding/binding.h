#ifndef YI_RTOS_BINDING_H
#define YI_RTOS_BINDING_H

#include "../manual-mode.h"
#include <stdint.h>

/* Message kinds are supplied by the integrator; no production ID is assigned.
 * The transport must copy each message and preserve FIFO order. Return 1 only
 * when delivery is guaranteed; return 0 only when nothing was delivered.
 * Enqueue must not invoke a consumer synchronously or re-enter this binding. */
struct binding_request {
    uint32_t kind;
    uint32_t token;
    enum usb_backend backend;
};
struct binding_ack {
    uint32_t kind;
    uint32_t token;
    enum usb_backend backend;
};
struct binding_transport {
    int (*post_request)(void *ctx, const struct binding_request *request);
    int (*post_ack)(void *ctx, const struct binding_ack *ack);
    void *ctx;
    uint32_t request_kind;
    uint32_t ack_kind;
};
struct binding_gui {
    struct binding_transport transport;
    uint32_t last_token;
    uint32_t pending;
    enum usb_backend pending_backend;
};
struct binding_owner {
    struct binding_transport transport;
    struct manual_mode policy;
    uint32_t last_seen;
};

int binding_gui_init(struct binding_gui *gui, const struct binding_transport *transport);
int binding_owner_init(struct binding_owner *owner, const struct binding_transport *transport);
/* GUI-thread only: one outstanding choice; a failed enqueue creates no pending. */
int binding_gui_request(struct binding_gui *gui, enum usb_backend backend);
/* GUI-thread only: returns 1 solely for a matching accepted ACK. */
int binding_gui_ack(struct binding_gui *gui, const struct binding_ack *ack);
/* AppHandler owner only: readiness flags are external trusted confirmations. */
int binding_owner_ready(struct binding_owner *owner, int boot, int absent, int idle);
/* AppHandler owner only: accept/reject without saving SetupPref or starting USB. */
int binding_owner_request(struct binding_owner *owner, const struct binding_request *request);
/* Invoke once per fresh CONNECT, before stock backend selection. Caller maps the
 * returned action in a scoped read. NONE means do not start a second backend. */
enum usb_start_action binding_owner_connect(struct binding_owner *owner, uint64_t session);

#endif
