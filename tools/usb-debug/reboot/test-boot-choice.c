/* Enumerate the finite event graph of the offline 19zh selector. */
#include "boot-choice.h"

/* Zig cc defines NDEBUG at -O2. The checks must run on both targets. */
#undef NDEBUG
#include <assert.h>
#include <stdio.h>

/* Deliberately identical low 32 bits on ARM. */
#define OLD UINT64_C(0x100000007)
#define NOW UINT64_C(0x200000007)

enum input {
    MARKER, FALLBACK, DRAIN, PREPARE, READY_PACKET, GRANT_PACKET, FAIL_LOCAL,
    LOSE_RTOS, LOSE_LINUX, STALE_READY, STALE_GRANT, STALE_DRAIN,
    STALE_MARKER, STALE_FALLBACK, COUNT
};

struct model {
    struct arbiter a;
    struct receiver r;
    /* History observed by the simulated transport and device, not the selector. */
    bool marker, fallback, drained, ready_sent, grant_sent, files_started, linux_started;
};

static const struct model fresh = { .a = { .boot = NOW }, .r = { .boot = NOW } };

static enum action step(struct model *m, enum input i)
{
    enum action out = NONE;
    enum owner before = m->a.owner;
    switch (i) {
    case MARKER:
        m->marker = true;
        out = decide(&m->a, NOW, NOW, REQUEST_RNDIS);
        break;
    case FALLBACK:
        m->fallback = true;
        out = decide(&m->a, NOW, NOW, USE_FILES);
        break;
    case DRAIN:
        if (m->marker || m->fallback)
            m->drained = true;
        out = decide(&m->a, NOW, NOW, RELEASED);
        break;
    case PREPARE:
        out = prepare(&m->r, NOW);
        break;
    case READY_PACKET:
        /* Any previously sent packet can be delayed or delivered repeatedly.
         * Loss is the alternative of not delivering it at all. */
        if (m->ready_sent)
            out = decide(&m->a, NOW, NOW, LINUX_READY);
        break;
    case GRANT_PACKET:
        if (m->grant_sent)
            out = receive_grant(&m->r, NOW, NOW);
        break;
    case FAIL_LOCAL:
        stop_receiver(&m->r);
        break;
    case LOSE_RTOS:
        out = decide(&m->a, 0, NOW, USE_FILES);
        assert(!m->a.boot && out == NONE);
        break;
    case LOSE_LINUX:
        out = prepare(&m->r, 0);
        assert(m->r.state == STOPPED && out == NONE);
        break;
    case STALE_READY:
        out = decide(&m->a, NOW, OLD, LINUX_READY);
        assert(out == NONE);
        break;
    case STALE_GRANT:
        out = receive_grant(&m->r, NOW, OLD);
        assert(out == NONE);
        break;
    case STALE_DRAIN:
        out = decide(&m->a, NOW, OLD, RELEASED);
        assert(out == NONE);
        break;
    case STALE_MARKER:
        out = decide(&m->a, NOW, OLD, REQUEST_RNDIS);
        assert(out == NONE);
        break;
    case STALE_FALLBACK:
        out = decide(&m->a, NOW, OLD, USE_FILES);
        assert(out == NONE);
        break;
    default:
        assert(0);
    }

    switch (out) {
    case SEND_HELLO:
        assert(0); /* Only the transport initiates a handshake. */
        break;
    case SEND_READY:
        assert(i == PREPARE && m->r.state == PREPARED);
        m->ready_sent = true;
        break;
    case SEND_GRANT:
        assert(m->a.boot && m->a.owner == LINUX_USB && m->ready_sent);
        assert(m->marker && m->drained && !m->files_started);
        assert(m->grant_sent || !m->fallback);
        m->grant_sent = true;
        break;
    case START_FILES:
        assert(m->a.boot && m->a.owner == FILES && m->fallback && m->drained);
        assert(!m->files_started && !m->grant_sent);
        m->files_started = true;
        break;
    case START_LINUX_USB:
        assert(i == GRANT_PACKET && m->ready_sent && m->grant_sent);
        assert(!m->linux_started && !m->files_started);
        m->linux_started = true;
        break;
    case NONE:
        break;
    }
    assert(before == UNDECIDED || m->a.owner == before);
    assert((m->a.owner == FILES) == m->files_started);
    assert((m->a.owner == LINUX_USB) == m->grant_sent);
    assert(!(m->linux_started && m->files_started));
    return out;
}

/* All varying fields, no struct padding. The boot ID is either NOW or zero. */
static unsigned key(const struct model *m)
{
    unsigned n = (unsigned)m->a.owner * 4 + m->r.state;
    const bool flags[] = {
        m->a.boot != 0, m->a.requested, m->a.fallback, m->a.released, m->a.ready,
        m->marker, m->fallback, m->drained, m->ready_sent, m->grant_sent,
        m->files_started, m->linux_started
    };
    for (unsigned j = 0; j < sizeof flags / sizeof flags[0]; ++j)
        n = n * 2 + flags[j];
    return n;
}

static bool visited[12 * 4096];
static unsigned states, transitions;

static void explore(struct model m)
{
    unsigned k = key(&m);
    assert(k < sizeof visited / sizeof visited[0]);
    if (visited[k])
        return;
    visited[k] = true;
    ++states;
    for (unsigned i = 0; i < COUNT; ++i) {
        struct model next = m;
        step(&next, i);
        ++transitions;
        if (i >= STALE_READY)
            assert(key(&next) == k);
        explore(next);
    }
}

static void check_progress(void)
{
    struct model m = fresh;
    step(&m, PREPARE);
    step(&m, READY_PACKET);
    step(&m, MARKER);
    assert(step(&m, DRAIN) == SEND_GRANT);
    /* Lost grant, timeout, retry READY. */
    assert(step(&m, FALLBACK) == NONE);
    assert(step(&m, PREPARE) == SEND_READY);
    assert(step(&m, READY_PACKET) == SEND_GRANT);
    assert(step(&m, GRANT_PACKET) == START_LINUX_USB);

    m = fresh;
    step(&m, MARKER);
    step(&m, DRAIN);
    step(&m, PREPARE);
    assert(step(&m, READY_PACKET) == SEND_GRANT);
    assert(step(&m, GRANT_PACKET) == START_LINUX_USB);

    m = fresh;
    step(&m, DRAIN); /* too early: card read still pending */
    assert(step(&m, FALLBACK) == NONE);
    assert(step(&m, DRAIN) == START_FILES);
    step(&m, PREPARE);
    assert(step(&m, READY_PACKET) == NONE);

    m = fresh;
    step(&m, MARKER);
    step(&m, DRAIN);
    assert(step(&m, FALLBACK) == START_FILES);

    /* Refuse even a matching old packet if local state came from a snapshot. */
    struct receiver saved = { .boot = OLD, .state = PREPARED };
    struct arbiter old = { .boot = OLD, .requested = true, .released = true };
    assert(receive_grant(&saved, NOW, OLD) == NONE && saved.state == STOPPED);
    assert(decide(&old, NOW, OLD, LINUX_READY) == NONE && !old.boot);
}

static void check_reset_boundary(void)
{
    struct model m = fresh;
    step(&m, MARKER);
    step(&m, DRAIN);
    step(&m, PREPARE);
    assert(step(&m, READY_PACKET) == SEND_GRANT);

    /* A restarted RTOS has no trustworthy boot context. Delayed grants
     * may still be accepted by the *surviving* Linux, so keep Files shut. */
    struct arbiter restarted = {0};
    assert(decide(&restarted, NOW, NOW, USE_FILES) == NONE);
    assert(decide(&restarted, NOW, NOW, RELEASED) == NONE);
    assert(step(&m, GRANT_PACKET) == START_LINUX_USB);

    /* Negative control: lying about a full reset really would allow both. */
    restarted.boot = NOW;
    assert(decide(&restarted, NOW, NOW, USE_FILES) == NONE);
    assert(decide(&restarted, NOW, NOW, RELEASED) == START_FILES);
    assert(m.linux_started);
}

int main(void)
{
    check_progress();
    check_reset_boundary();
    explore(fresh);
    printf("PASS: %u states, %u transitions\n", states, transitions);
    return 0;
}
