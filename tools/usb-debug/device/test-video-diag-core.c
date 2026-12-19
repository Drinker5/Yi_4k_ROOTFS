#include "video-diag-core.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define CHECK(x) do { if (!(x)) { \
    fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #x); \
    exit(1); \
} } while (0)

struct input { const unsigned char *data; size_t len, pos, chunk; enum vd_read_status end; unsigned calls; };
static enum vd_read_status read_input(void *p, unsigned char *out, size_t cap, size_t *n)
{
    struct input *in = p;
    size_t remaining = in->len - in->pos;
    ++in->calls;
    *n = 0;
    if (!remaining)
        return in->end;
    *n = remaining < in->chunk ? remaining : in->chunk;
    if (*n > cap) *n = cap;
    memcpy(out, in->data + in->pos, *n);
    in->pos += *n;
    return VD_DATA;
}
static bool config(const unsigned char *text, size_t len, size_t chunk, enum vd_read_status end,
                   enum vd_access access, unsigned *calls)
{
    struct input in = {text, len, 0, chunk, end, 0};
    bool result = vd_config(read_input, &in, access);
    *calls = in.calls;
    return result;
}
struct fault { enum vd_read_status status; size_t reported; unsigned calls; };
static enum vd_read_status faulty(void *p, unsigned char *out, size_t cap, size_t *n)
{
    struct fault *f = p;
    (void)out;
    ++f->calls;
    *n = f->reported == SIZE_MAX ? cap + 1 : f->reported;
    return f->status;
}
static void check_records(const struct vd_session *s)
{
    CHECK(s->count == VD_EVENTS_MAX);
    for (unsigned i = 0; i < VD_EVENTS_MAX; ++i) {
        CHECK(s->records[i].event == (i % 2 ? VD_SUBSCRIBE : VD_SESSION_START));
        CHECK(s->records[i].value == i);
    }
}
int main(void)
{
    /* Independently specified on-wire bytes, not execution-charset literals. */
    static const unsigned char on[] = {
        118, 105, 100, 101, 111, 95, 100, 105, 97, 103, 61, 49, 10
    };
    unsigned char bad[VD_CONFIG_MAX + 1];
    struct fault f;
    unsigned calls;
    struct vd_session s;
    CHECK(config(on, sizeof on, 1, VD_EOF, VD_READY, &calls));
    CHECK(calls == sizeof on + 1);
    for (size_t i = 0; i < sizeof on; ++i) {
        memcpy(bad, on, sizeof on);
        bad[i] ^= 0x80;
        CHECK(!config(bad, sizeof on, 2, VD_EOF, VD_READY, &calls));
    }
    CHECK(!config(on, 0, 1, VD_EOF, VD_READY, &calls));
    CHECK(!config(on, sizeof on - 1, 2, VD_EOF, VD_READY, &calls));
    memcpy(bad, on, sizeof on); bad[sizeof on] = 0;
    CHECK(!config(bad, sizeof on + 1, 2, VD_EOF, VD_READY, &calls));
    CHECK(!config(on, sizeof on, 2, VD_ERROR, VD_READY, &calls));
    CHECK(!config(on, 5, 2, VD_ERROR, VD_READY, &calls));
    CHECK(!config(on, 0, 1, VD_MISSING, VD_READY, &calls));
    memset(bad, 0x78, sizeof bad);
    CHECK(!config(bad, VD_CONFIG_MAX, 1, VD_EOF, VD_READY, &calls) && calls == 33);
    CHECK(!config(bad, VD_CONFIG_MAX + 1, 1, VD_EOF, VD_READY, &calls) && calls == 33);
    CHECK(!config(on, sizeof on, 1, VD_EOF, VD_BUSY, &calls) && !calls);
    CHECK(!config(on, sizeof on, 1, VD_EOF, VD_UNKNOWN, &calls) && !calls);
    f = (struct fault){(enum vd_read_status)99, 0, 0};
    CHECK(!vd_config(faulty, &f, VD_READY) && f.calls == 1);
    f = (struct fault){VD_DATA, 0, 0};
    CHECK(!vd_config(faulty, &f, VD_READY) && f.calls == 1);
    f = (struct fault){VD_EOF, 1, 0};
    CHECK(!vd_config(faulty, &f, VD_READY) && f.calls == 1);
    f = (struct fault){VD_DATA, SIZE_MAX, 0};
    CHECK(!vd_config(faulty, &f, VD_READY) && f.calls == 1);
    vd_init(&s, false, VD_READY, 1, 2);
    CHECK(!vd_emit(&s, VD_SESSION_START, 0) && !s.count && !s.lost);
    vd_init(&s, true, VD_BUSY, 1, 2);
    CHECK(!vd_emit(&s, VD_SESSION_START, 0));
    vd_init(&s, true, VD_READY, 0, 2);
    CHECK(!s.enabled);
    vd_init(&s, true, VD_READY, 1, 0);
    CHECK(!s.enabled);
    vd_init(&s, true, VD_READY, 1, 2);
    CHECK(s.enabled && s.build_id == 1 && s.session_id == 2);
    CHECK(!vd_emit(&s, (enum vd_event)99, 0) && !s.count);
    for (unsigned i = 0; i < VD_EVENTS_MAX; ++i)
        CHECK(vd_emit(&s, i % 2 ? VD_SUBSCRIBE : VD_SESSION_START, i));
    check_records(&s);
    CHECK(!vd_emit(&s, VD_SEND_ERROR, 4) && s.lost == 1);
    check_records(&s);
    s.lost = UINT32_MAX - 1;
    CHECK(!vd_emit(&s, VD_SEND_ERROR, 4) && s.lost == UINT32_MAX);
    CHECK(!vd_emit(&s, VD_SEND_ERROR, 4) && s.lost == UINT32_MAX);
    check_records(&s);
    vd_revoke(&s);
    CHECK(!vd_emit(&s, VD_SESSION_STOP, 0) && s.count == VD_EVENTS_MAX && s.lost == UINT32_MAX);
    check_records(&s);
    puts("PASS video-diag-core: config, partial/error, gating, overflow, revoke");
    return 0;
}
