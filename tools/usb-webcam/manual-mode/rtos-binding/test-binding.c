#include "binding.h"
#include <assert.h>
#include <stdio.h>

/* Deliberately a synthetic FIFO, not the camera AppHandler queue. */
struct test_queue {
    struct binding_request request;
    struct binding_ack ack;
    int request_queued, ack_queued, fail_request, fail_ack;
};
static int post_request(void *p, const struct binding_request *r)
{
    struct test_queue *q = p;
    if (q->fail_request || q->request_queued) return 0;
    q->request = *r;
    q->request_queued = 1;
    return 1;
}
static int post_ack(void *p, const struct binding_ack *a)
{
    struct test_queue *q = p;
    if (q->fail_ack || q->ack_queued) return 0;
    q->ack = *a;
    q->ack_queued = 1;
    return 1;
}
static void init(struct binding_gui *g, struct binding_owner *o, struct test_queue *q)
{
    struct binding_transport t = {post_request, post_ack, q, 0x1234, 0x1235};
    assert(binding_gui_init(g, &t) && binding_owner_init(o, &t));
    assert(binding_owner_ready(o, 1, 1, 1));
}
int main(void)
{
    struct binding_gui g;
    struct binding_owner o;
    struct test_queue q = {0};
    struct binding_ack stale;
    init(&g, &o, &q);
    assert(binding_gui_request(&g, USB_WEBCAM) && q.request_queued);
    assert(!q.ack_queued && o.policy.choice.selected == USB_FILES);
    assert(binding_owner_request(&o, &q.request) && q.ack_queued);
    stale = q.ack;
    stale.token++;
    assert(!binding_gui_ack(&g, &stale) && g.pending);
    assert(binding_gui_ack(&g, &q.ack) && !g.pending);
    assert(!binding_gui_ack(&g, &q.ack));
    assert(binding_owner_connect(&o, 1) == USB_START_WEBCAM);
    assert(!binding_owner_request(&o, &q.request)); /* replay */
    assert(binding_owner_connect(&o, 1) == USB_START_NONE);

    q = (struct test_queue){0};
    init(&g, &o, &q);
    assert(binding_owner_connect(&o, 1) == USB_START_FILES);
    assert(binding_gui_request(&g, USB_WEBCAM));
    assert(!binding_owner_request(&o, &q.request));
    assert(!q.ack_queued && o.policy.choice.selected == USB_FILES);

    q = (struct test_queue){0};
    init(&g, &o, &q);
    q.fail_request = 1;
    assert(!binding_gui_request(&g, USB_WEBCAM) && !g.pending);
    assert(binding_owner_connect(&o, 1) == USB_START_FILES);

    q = (struct test_queue){0};
    init(&g, &o, &q);
    q.fail_ack = 1;
    assert(binding_gui_request(&g, USB_WEBCAM));
    assert(!binding_owner_request(&o, &q.request));
    assert(g.pending && o.policy.choice.selected == USB_FILES && !q.ack_queued);
    assert(binding_owner_connect(&o, 1) == USB_START_FILES);
    puts("PASS synthetic FIFO: accepted webcam; CONNECT-first and failures stay Files");
    return 0;
}
