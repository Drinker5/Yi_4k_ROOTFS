#include "video-diag-core.h"
#include <string.h>

bool vd_config(vd_reader reader, void *ctx, enum vd_access access)
{
    static const unsigned char on[] = {
        0x76, 0x69, 0x64, 0x65, 0x6f, 0x5f, 0x64,
        0x69, 0x61, 0x67, 0x3d, 0x31, 0x0a
    };
    unsigned char buf[VD_CONFIG_MAX + 1];
    size_t used = 0;
    if (access != VD_READY || !reader)
        return false;
    for (;;) {
        size_t n = 0;
        enum vd_read_status status = reader(ctx, buf + used, sizeof buf - used, &n);
        if (n > sizeof buf - used)
            return false;
        if (status == VD_EOF)
            return n == 0 && used == sizeof on &&
                   memcmp(buf, on, sizeof on) == 0;
        if (status != VD_DATA || n == 0)
            return false;
        used += n;
        if (used > VD_CONFIG_MAX)
            return false;
    }
}

void vd_init(struct vd_session *s, bool configured, enum vd_access access,
             uint32_t build_id, uint32_t session_id)
{
    memset(s, 0, sizeof *s);
    s->enabled = configured && access == VD_READY && build_id && session_id;
    s->build_id = build_id;
    s->session_id = session_id;
}

void vd_revoke(struct vd_session *s)
{
    s->enabled = false;
}

bool vd_emit(struct vd_session *s, enum vd_event event, uint32_t value)
{
    if (!s->enabled)
        return false;
    if (event < VD_SESSION_START || event > VD_SEND_ERROR)
        return false;
    if (s->count == VD_EVENTS_MAX) {
        if (s->lost != UINT32_MAX)
            ++s->lost;
        return false;
    }
    s->records[s->count].event = event;
    s->records[s->count].value = value;
    ++s->count;
    return true;
}
