#include "binding.h"
#include <stddef.h>

static int transport_valid(const struct binding_transport *t)
{
    return t && t->post_request && t->post_ack && t->request_kind &&
           t->ack_kind && t->request_kind != t->ack_kind;
}

int binding_gui_init(struct binding_gui *g, const struct binding_transport *t)
{
    if (!g || !transport_valid(t)) return 0;
    g->transport = *t;
    g->last_token = 0;
    g->pending = 0;
    g->pending_backend = USB_FILES;
    return 1;
}

int binding_owner_init(struct binding_owner *o, const struct binding_transport *t)
{
    if (!o || !transport_valid(t)) return 0;
    o->transport = *t;
    o->last_seen = 0;
    /* No start or UI callbacks: only the serialized owner handles effects. */
    manual_mode_init(&o->policy, NULL, NULL, NULL);
    return 1;
}

int binding_gui_request(struct binding_gui *g, enum usb_backend backend)
{
    struct binding_request req;
    if (!g || g->pending || g->last_token == UINT32_MAX ||
        (backend != USB_FILES && backend != USB_WEBCAM)) return 0;
    req.kind = g->transport.request_kind;
    req.token = ++g->last_token; /* never reuse a token, including on failure */
    req.backend = backend;
    g->pending = req.token;
    g->pending_backend = backend;
    if (!g->transport.post_request(g->transport.ctx, &req)) {
        g->pending = 0;
        return 0;
    }
    return 1;
}

int binding_gui_ack(struct binding_gui *g, const struct binding_ack *ack)
{
    if (!g || !ack || ack->kind != g->transport.ack_kind || !g->pending ||
        ack->token != g->pending || ack->backend != g->pending_backend) return 0;
    g->pending = 0;
    return 1;
}

int binding_owner_ready(struct binding_owner *o, int boot, int absent, int idle)
{
    return o && manual_mode_ready(&o->policy, boot, absent, idle);
}

int binding_owner_request(struct binding_owner *o, const struct binding_request *r)
{
    struct usb_choice before;
    struct binding_ack ack;
    if (!o || !r || r->kind != o->transport.request_kind ||
        !r->token || r->token <= o->last_seen ||
        (r->backend != USB_FILES && r->backend != USB_WEBCAM)) return 0;
    o->last_seen = r->token;
    before = o->policy.choice;
    if (!manual_mode_select(&o->policy, r->backend)) return 0;
    ack.kind = o->transport.ack_kind;
    ack.token = r->token;
    ack.backend = r->backend;
    if (!o->transport.post_ack(o->transport.ctx, &ack)) {
        /* No callback or consumer can run synchronously under the contract. */
        o->policy.choice = before;
        return 0;
    }
    return 1;
}

enum usb_start_action binding_owner_connect(struct binding_owner *o, uint64_t session)
{
    return o ? manual_mode_connect(&o->policy, session) : USB_START_NONE;
}
