#include "boot-link.h"
#include <string.h>

/* RPMsg payload only. No native structs or unaligned 64-bit loads on ARM. */
static const char hello[] = "YIB1HELO";
static const char ready[] = "YIB1RDY!";
static const char grant[] = "YIB1GRNT";

static void encode(struct frame *out, const char tag[8], uint64_t boot)
{
    memcpy(out->data, tag, 8);
    for (unsigned i = 0; i < 8; ++i)
        out->data[8 + i] = (uint8_t)(boot >> (8 * i));
}

static bool matches(const void *data, size_t len, const char tag[8], uint64_t live)
{
    struct frame expected;
    encode(&expected, tag, live);
    return data && len == sizeof expected.data && !memcmp(data, expected.data, len);
}

enum action rtos_tick(struct rtos_link *r, uint64_t live, struct frame *out)
{
    struct arbiter *a = &r->choice;
    if (!arbiter_current(a, live) || !out || a->owner != UNDECIDED || a->fallback || a->ready)
        return NONE;
    encode(out, hello, live);
    r->hello_sent = true;
    return SEND_HELLO;
}

static enum action publish(enum action action, uint64_t live, struct frame *out)
{
    if (action != SEND_GRANT)
        return action;
    if (!out)
        return NONE; /* A duplicate READY will retry the same decision. */
    encode(out, grant, live);
    return SEND_GRANT;
}

enum action rtos_local(struct rtos_link *r, uint64_t live, uint64_t origin,
                       enum boot_event event, struct frame *out)
{
    if (!arbiter_current(&r->choice, live) || event == LINUX_READY)
        return NONE;
    return publish(decide(&r->choice, live, origin, event), live, out);
}

enum action rtos_rx(struct rtos_link *r, uint64_t live, const void *data,
                    size_t len, struct frame *out)
{
    if (!arbiter_current(&r->choice, live) || !r->hello_sent || !matches(data, len, ready, live))
        return NONE;
    return publish(decide(&r->choice, live, live, LINUX_READY), live, out);
}

enum action linux_tick(struct linux_link *l, uint64_t live, bool prepared, struct frame *out)
{
    if (!receiver_current(&l->choice, live) || !l->hello)
        return NONE;
    if (!prepared && l->choice.state == PREPARED)
        stop_receiver(&l->choice);
    if (!prepared || !out || prepare(&l->choice, live) != SEND_READY)
        return NONE;
    encode(out, ready, live);
    return SEND_READY;
}

enum action linux_rx(struct linux_link *l, uint64_t live, const void *data, size_t len)
{
    if (!receiver_current(&l->choice, live))
        return NONE;
    if (matches(data, len, hello, live))
        l->hello = true;
    else if (matches(data, len, grant, live))
        return receive_grant(&l->choice, live, live);
    return NONE;
}
