/* Finite, offline contract model; not a model of camera implementation. */
#include "boot-choice.h"
#undef NDEBUG
#include <assert.h>
#include <stdio.h>

#define OLD UINT64_C(1)
#define NOW UINT64_C(2)
enum event { CLOSE, DISPATCH, COMPLETE, CONFIRM, STALE, TIMEOUT, READY, SUBMIT, EVENTS };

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

static void confirm(struct model *m, uint64_t generation, bool ignore_generation)
{
    if ((generation == NOW || ignore_generation) &&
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
        case CONFIRM:
        case STALE:
            confirm(&m, order[i] == CONFIRM ? NOW : OLD, false);
            break;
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
    /* Same handler, first with correct generation check, then deliberately bad. */
    confirm(&m, OLD, false);
    assert(!safe(&m));
    assert(m.a.owner == UNDECIDED && !m.a.released);
    confirm(&m, OLD, true);
    assert(safe(&m));
    assert(decide(&m.a, NOW, NOW, RELEASED) == START_FILES);
    assert(m.a.owner == FILES); /* accepted stale barrier caused Files */
}

int main(void)
{
    unsigned order[EVENTS];
    negative_controls();
    permute(order, 0, 0);
    assert(schedules == 40320 && files && linux_usb && blocked && waited && rejected);
    printf("PASS card-drain: %u schedules; files=%u linux=%u blocked=%u; "
           "timeout-wait-files=%u rejected=%u; negative-controls=2\n",
           schedules, files, linux_usb, blocked, waited, rejected);
    return 0;
}
