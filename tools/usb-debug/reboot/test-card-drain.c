/* Finite, offline contract model; not a model of camera implementation. */
#include "boot-choice.h"
#undef NDEBUG
#include <assert.h>
#include <stdio.h>

#define OLD UINT64_C(1)
#define NOW UINT64_C(2)
enum event { CLOSE, DISPATCH, COMPLETE, CONFIRM, STALE, PRIOR, TIMEOUT, READY, SUBMIT, EVENTS };

/* A delayed acknowledgement can also be from an earlier flush in this boot.
 * The lower layer must echo the identity captured when the flush was issued. */
struct receipt { uint64_t boot; unsigned batch; };
static const struct receipt current = { NOW, 2 }, previous = { NOW, 1 }, old = { OLD, 2 };

struct model {
    struct arbiter a;
    unsigned queued, running, completed, released, rejected;
    bool closed, confirmed, timeout_wait;
};

static unsigned schedules, files, linux_usb, blocked, waited, rejected;

/* Confirmation is a barrier for this closed set, not just a callback.
 * The model assumes completions and the barrier faithfully describe I/O. */
static bool safe(const struct model *m)
{
    return m->closed && !m->queued && !m->running && m->confirmed;
}

static void confirm(struct model *m, struct receipt ack)
{
    if (ack.boot == m->a.boot && ack.batch == current.batch &&
        m->closed && !m->queued && !m->running && m->completed)
        m->confirmed = true;
}

static void run(const unsigned order[EVENTS])
{
    struct model m = { .a = { .boot = NOW }, .queued = 1 };
    unsigned pos[EVENTS];
    bool barrier;
    enum action out;
    for (unsigned i = 0; i < EVENTS; ++i) pos[order[i]] = i;
    /* Oracle depends only on the permutation, not on simulated state. */
    barrier = pos[DISPATCH] < pos[COMPLETE] &&
              pos[COMPLETE] < pos[CONFIRM] &&
              pos[CLOSE] < pos[SUBMIT] && pos[CLOSE] < pos[CONFIRM];
    assert(decide(&m.a, NOW, NOW, REQUEST_RNDIS) == NONE);
    for (unsigned i = 0; i < EVENTS; ++i) {
        bool released_before = barrier && pos[CONFIRM] < i;
        bool linux_before = released_before && pos[READY] < i &&
                            pos[READY] < pos[TIMEOUT] &&
                            pos[CONFIRM] < pos[TIMEOUT];
        enum action expected = NONE;
        out = NONE;
        switch (order[i]) {
        case CLOSE: m.closed = true; break;
        case DISPATCH:
            if (m.queued) { --m.queued; ++m.running; }
            break;
        case COMPLETE:
            if (m.running) { --m.running; ++m.completed; }
            break;
        case CONFIRM: confirm(&m, current); break;
        case STALE: confirm(&m, old); break;
        case PRIOR: confirm(&m, previous); break;
        case TIMEOUT:
            if (!safe(&m)) m.timeout_wait = true;
            out = decide(&m.a, NOW, NOW, USE_FILES);
            if (released_before && !linux_before) expected = START_FILES;
            break;
        case READY:
            out = decide(&m.a, NOW, NOW, LINUX_READY);
            if (released_before && pos[TIMEOUT] > i) expected = SEND_GRANT;
            break;
        case SUBMIT:
            if (m.closed) ++m.rejected;
            else ++m.queued;
            break;
        default: assert(0);
        }
        assert(out == expected);
        if (safe(&m) && !m.released) {
            ++m.released;
            out = decide(&m.a, NOW, NOW, RELEASED);
            expected = pos[TIMEOUT] < i ? START_FILES :
                       pos[READY] < i ? SEND_GRANT : NONE;
            assert(barrier && i == pos[CONFIRM] && out == expected);
        }
        assert(m.released == (unsigned)(barrier && pos[CONFIRM] <= i));
        assert(!m.released || safe(&m));
        assert(m.a.owner == UNDECIDED || (m.released == 1 && safe(&m)));
        assert(!m.a.released || m.released == 1);
        {
            enum owner owner = UNDECIDED;
            if (barrier && pos[CONFIRM] <= i) {
                if (pos[READY] <= i && pos[READY] < pos[TIMEOUT] &&
                    pos[CONFIRM] < pos[TIMEOUT])
                    owner = LINUX_USB;
                else if (pos[TIMEOUT] <= i)
                    owner = FILES;
            }
            assert(m.a.owner == owner);
        }
    }
    ++schedules;
    files += m.a.owner == FILES;
    linux_usb += m.a.owner == LINUX_USB;
    blocked += m.a.owner == UNDECIDED;
    waited += m.timeout_wait && m.a.owner == FILES;
    rejected += m.rejected;
}

static void permute(unsigned order[EVENTS], unsigned used, unsigned depth)
{
    if (depth == EVENTS) { run(order); return; }
    for (unsigned i = 0; i < EVENTS; ++i)
        if (!(used & (1u << i))) {
            order[depth] = i;
            permute(order, used | (1u << i), depth + 1);
        }
}

static void negative_controls(void)
{
    /* A queued operation was dispatched, but the lower layer is still busy. */
    struct model m = { .a = { .boot = NOW }, .running = 1, .closed = true };
    assert(decide(&m.a, NOW, NOW, USE_FILES) == NONE);
    assert(!m.queued && !safe(&m)); /* weak criterion: empty software queue */
    assert(decide(&m.a, NOW, NOW, RELEASED) == START_FILES);
    assert(m.running && !m.confirmed); /* premature observable decision */

    m = (struct model){ .a = { .boot = NOW }, .closed = true, .completed = 1 };
    assert(decide(&m.a, NOW, NOW, USE_FILES) == NONE);
    confirm(&m, old);
    assert(!safe(&m));
    assert(m.a.owner == UNDECIDED && !m.a.released);
    /* A weak adapter that stamps the current boot on receipt loses origin. */
    confirm(&m, (struct receipt){ NOW, old.batch });
    assert(safe(&m));
    assert(decide(&m.a, NOW, NOW, RELEASED) == START_FILES);

    m = (struct model){ .a = { .boot = NOW }, .closed = true, .completed = 1 };
    assert(decide(&m.a, NOW, NOW, REQUEST_RNDIS) == NONE);
    assert(decide(&m.a, NOW, NOW, LINUX_READY) == NONE);
    confirm(&m, previous);
    assert(!safe(&m) && m.a.owner == UNDECIDED);
    /* Negative control: checking only the boot accepts a prior flush. */
    if (previous.boot == m.a.boot)
        assert(decide(&m.a, NOW, NOW, RELEASED) == SEND_GRANT);
    assert(!m.confirmed && m.a.owner == LINUX_USB);
}

int main(void)
{
    unsigned order[EVENTS];
    permute(order, 0, 0);
    negative_controls();
    assert(schedules == 362880 && files && linux_usb && blocked && waited && rejected);
    printf("PASS card-drain: %u schedules; files=%u linux=%u blocked=%u; "
           "timeout-wait-files=%u rejected=%u; negative-controls=3\n",
           schedules, files, linux_usb, blocked, waited, rejected);
    return 0;
}
