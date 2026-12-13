/* Private single-sector replay helper. No SD samples are supplied. */
#include "sd-observer.h"
#undef NDEBUG
#include <assert.h>
#include <string.h>

int main(int argc, char **argv)
{
    assert(argc >= 4 && !strcmp(argv[2], "begin"));
    assert(!strcmp(argv[1], "0") || !strcmp(argv[1], "1"));
    unsigned completed = argv[1][0] - '0';
    struct rtos_link r = { .choice.boot = 1 };
    struct drain d = {0};
    struct frame out;
    struct sd_observer o;
    struct sd_observer_event e = { .boot = 1, .batch = 2, .media = 3, .init = 4 };
    assert(rtos_local(&r, 1, 1, USE_FILES, &out) == NONE);
    assert(sd_observer_begin(&o, &d, &r, 1, 2, 3, 4));
    bool blocked = false;
    for (int i = 2; i < argc; ++i) {
        const char *s = argv[i];
        ++e.seq;
        e.a = 0;
        if (!strcmp(s, "begin")) {
            e.kind = OBS_WRITE_BEGIN;
            e.a = 1;
        } else if (!strcmp(s, "error"))
            e.kind = OBS_ATTEMPT_ERROR;
        else if (!strcmp(s, "init"))
            e.kind = OBS_INIT_START;
        else if (!strcmp(s, "initialized"))
            e.kind = OBS_INIT_OK;
        else if (!strcmp(s, "lost"))
            e.kind = OBS_LOST;
        else if (!strcmp(s, "failed"))
            e.kind = OBS_WRITE_FAILED;
        else {
            assert(!strcmp(s, "ok"));
            e.kind = OBS_WRITE_OK;
            e.a = completed;
        }
        blocked |= e.kind == OBS_LOST || e.kind == OBS_WRITE_FAILED;
        assert(sd_observer_event(&o, 1, &e) == !blocked);
        if (e.kind == OBS_INIT_START)
            ++e.init;
        if (e.kind == OBS_WRITE_OK)
            ++e.write;
        assert(o.init == e.init && o.write == e.write && o.requested == 1);
        assert(o.failed == blocked && d.phase == (blocked ? DRAIN_BLOCKED : FENCING));
        if (!blocked)
            assert(o.next == e.seq + 1 && o.writing == !e.write);
    }
    assert(o.completed == completed && blocked == !completed);
    if (!blocked) {
        /* Model only: remove every non-card obstacle to release. */
        const enum sd_observer_kind controls[] = {
            OBS_CLOSE_BATCH, OBS_LINUX_FENCED, OBS_RTOS_FENCED,
            OBS_SYNC_OK, OBS_DIRTY_CLEAR, OBS_SD_BEGIN
        };
        e.a = 0;
        for (unsigned i = 0; i < sizeof controls / sizeof *controls; ++i) {
            ++e.seq;
            e.kind = controls[i];
            assert(sd_observer_event(&o, 1, &e));
        }
        assert(d.phase == FLUSH_PENDING && o.clean && o.collecting);
        assert(r.choice.boot == 1 && r.choice.fallback && !o.failed);
    }
    assert(!o.trace.count && sd_observer_commit(&o, 1, &out) == NONE);
    assert(o.committed == !blocked && o.failed && d.phase == DRAIN_BLOCKED);
    assert(r.choice.owner == UNDECIDED && !r.choice.released);
    return 0;
}
