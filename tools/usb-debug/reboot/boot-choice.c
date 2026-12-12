#include "boot-choice.h"

bool arbiter_current(struct arbiter *a, uint64_t live)
{
    if (!live || live != a->boot)
        a->boot = 0; /* partial restart or incompatible snapshot: latch closed */
    return a->boot != 0;
}

enum action decide(struct arbiter *a, uint64_t live, uint64_t origin, enum boot_event event)
{
    if (!arbiter_current(a, live) || origin != live || a->owner == FILES)
        return NONE;
    if (a->owner == LINUX_USB)
        return event == LINUX_READY ? SEND_GRANT : NONE;

    switch (event) {
    case REQUEST_RNDIS:
        a->requested = true;
        break;
    case USE_FILES:
        a->fallback = true;
        break;
    case RELEASED:
        /* Never bank a release before the read has finished or been cancelled. */
        if (!a->requested && !a->fallback)
            return NONE;
        a->released = true;
        break;
    case LINUX_READY:
        a->ready = true;
        break;
    default:
        return NONE;
    }
    if (!a->released)
        return NONE;
    if (a->fallback) {
        a->owner = FILES;
        return START_FILES;
    }
    if (a->requested && a->ready) {
        /* Commit before exposing the grant, even if sending it later fails. */
        a->owner = LINUX_USB;
        return SEND_GRANT;
    }
    return NONE;
}

void stop_receiver(struct receiver *r)
{
    /* A local failure is not proof of hardware release. Never reopen Files. */
    r->state = STOPPED;
}

bool receiver_current(struct receiver *r, uint64_t live)
{
    if (!live || live != r->boot)
        stop_receiver(r);
    return r->state != STOPPED;
}

enum action prepare(struct receiver *r, uint64_t live)
{
    if (!receiver_current(r, live) || r->state == STARTED)
        return NONE;
    r->state = PREPARED;
    return SEND_READY; /* retry allowed until a grant arrives */
}

enum action receive_grant(struct receiver *r, uint64_t live, uint64_t origin)
{
    if (!receiver_current(r, live) || origin != live || r->state != PREPARED)
        return NONE;
    r->state = STARTED;
    return START_LINUX_USB;
}
