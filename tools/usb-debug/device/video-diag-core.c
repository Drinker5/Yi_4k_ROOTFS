#include "video-diag-core.h"
#include <string.h>

enum vd_level vd_config(vd_reader reader, void *ctx, enum vd_access access)
{
    static const unsigned char legacy[] = {
        0x76,0x69,0x64,0x65,0x6f,0x5f,0x64,0x69,0x61,0x67,0x3d,0x31,0x0a
    };
    static const unsigned char v2_prefix[] = {
        0x76,0x69,0x64,0x65,0x6f,0x5f,0x64,0x69,0x61,0x67,0x3d,0x32,0x3a
    };
    unsigned char buf[VD_CONFIG_MAX + 1];
    size_t used = 0;
    if (access != VD_READY || !reader) return VD_OFF;
    for (;;) {
        size_t n = 0;
        enum vd_read_status status = reader(ctx, buf + used, sizeof buf - used, &n);
        if (n > sizeof buf - used) return VD_OFF;
        if (status == VD_EOF) {
            if (n) return VD_OFF;
            if (used == sizeof legacy && !memcmp(buf, legacy, sizeof legacy))
                return VD_ALL;
            if (used == sizeof v2_prefix + 2 && !memcmp(buf, v2_prefix, sizeof v2_prefix)
                && buf[sizeof v2_prefix + 1] == 0x0a) {
                if (buf[sizeof v2_prefix] == 0x31) return VD_LIFECYCLE;
                if (buf[sizeof v2_prefix] == 0x32) return VD_ALL;
            }
            return VD_OFF;
        }
        if (status != VD_DATA || n == 0) return VD_OFF;
        used += n;
        if (used > VD_CONFIG_MAX) return VD_OFF;
    }
}

void vd_init(struct vd_session *s, enum vd_level level, enum vd_access access,
             uint32_t build_id, uint32_t session_id)
{
    memset(s, 0, sizeof *s);
    if ((level == VD_LIFECYCLE || level == VD_ALL) &&
        access == VD_READY && build_id && session_id) s->level = level;
    s->build_id = build_id;
    s->session_id = session_id;
}
void vd_revoke(struct vd_session *s) { s->level = VD_OFF; }

bool vd_emit(struct vd_session *s, const struct vd_record *r)
{
    if (s->level == VD_OFF) return false;
    if (!r) { s->incomplete = true; return false; }
    if (r->event < VD_NEGOTIATION || r->event > VD_LOSS ||
        r->outcome > VD_OUTCOME_ERROR || r->timestamp_known > 1 ||
        r->length_known > 1 || r->descriptor > VD_DESC_MJPEG ||
        (!r->timestamp_known && r->timestamp != 0) ||
        (!r->length_known && r->length != 0)) {
        s->incomplete = true; return false;
    }
    if (r->event != VD_DESCRIPTOR_READY &&
        (r->descriptor != VD_DESC_UNKNOWN || r->length_known || r->length)) {
        s->incomplete = true; return false;
    }
    if (s->level == VD_LIFECYCLE && r->event > VD_SESSION_STOP) return false;
    if (s->has_sequence && r->sequence <= s->last_sequence) {
        s->incomplete = true; return false;
    }
    s->has_sequence = true;
    s->last_sequence = r->sequence;
    if (s->count == VD_EVENTS_MAX) {
        if (s->lost != UINT32_MAX) ++s->lost;
        return false;
    }
    s->records[s->count++] = *r;
    return true;
}

enum vd_decision vd_classify(const struct vd_session *s, bool closed, bool capture_complete)
{
    unsigned phase = 0;
    bool registered = false;
    if (!s || !closed || !capture_complete || s->incomplete ||
        s->lost || s->level != VD_ALL || s->count > VD_EVENTS_MAX)
        return VD_DECISION_UNKNOWN;
    for (size_t i = 0; i < s->count; ++i) {
        const struct vd_record *r = &s->records[i];
        if (r->outcome == VD_OUTCOME_UNKNOWN) return VD_DECISION_UNKNOWN;
        switch (r->event) {
        case VD_NEGOTIATION:
            if (phase != 0) return VD_DECISION_UNKNOWN;
            if (r->outcome == VD_OUTCOME_ERROR) phase = 4;
            else phase = 1;
            break;
        case VD_SESSION_START:
            if (phase != 1) return VD_DECISION_UNKNOWN;
            if (r->outcome == VD_OUTCOME_ERROR) phase = 4;
            else phase = 2;
            break;
        case VD_SUBSCRIBE:
            if (phase != 2 || r->outcome != VD_OUTCOME_OK) return VD_DECISION_UNKNOWN;
            phase = 3;
            break;
        case VD_PRODUCER_REGISTER:
            if (phase != 3 || registered || r->outcome != VD_OUTCOME_OK)
                return VD_DECISION_UNKNOWN;
            registered = true;
            break;
        case VD_QUEUE:
        case VD_TIMEOUT:
            if (phase != 3 || r->outcome != VD_OUTCOME_OK) return VD_DECISION_UNKNOWN;
            break;
        /* No submission correlation ID, so no USB event is safely classifiable.
         * Descriptor, stop, loss, or any unknown event also disqualifies. */
        case VD_DESCRIPTOR_READY:
        case VD_USB_SUBMIT:
        case VD_USB_COMPLETE:
        case VD_USB_ERROR:
        case VD_LOSS:
        case VD_SESSION_STOP:
        default:
            return VD_DECISION_UNKNOWN;
        }
    }
    if (phase == 4) return VD_PRESTART_FAILURE;
    if (phase == 3) return VD_PRODUCER_BUFFERS;
    return VD_DECISION_UNKNOWN;
}
