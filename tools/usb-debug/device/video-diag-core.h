/* Portable offline model; no firmware or hardware adapter. */
#ifndef YI_VIDEO_DIAG_CORE_H
#define YI_VIDEO_DIAG_CORE_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define VD_CONFIG_MAX 32u
#define VD_EVENTS_MAX 16u
enum vd_access { VD_UNKNOWN, VD_BUSY, VD_READY };
enum vd_read_status { VD_DATA, VD_EOF, VD_ERROR, VD_MISSING };
typedef enum vd_read_status (*vd_reader)(void *, unsigned char *, size_t, size_t *);

/* Numeric event codes only; never provide payload, pointers, or credentials. */
enum vd_event { VD_SESSION_START = 1, VD_SESSION_STOP, VD_SUBSCRIBE, VD_SEND_ERROR };
struct vd_record { enum vd_event event; uint32_t value; };
struct vd_session {
    bool enabled;
    uint32_t build_id, session_id, lost;
    size_t count;
    struct vd_record records[VD_EVENTS_MAX];
};
/* Caller supplies a bounded nonblocking callback outside realtime callbacks,
 * serializes operations, and ensures permission remains valid while reading.
 * Revoke via vd_revoke before any subsequent event when permission is lost. */
bool vd_config(vd_reader reader, void *ctx, enum vd_access access);
void vd_init(struct vd_session *s, bool configured, enum vd_access access,
             uint32_t build_id, uint32_t session_id);
void vd_revoke(struct vd_session *s);
bool vd_emit(struct vd_session *s, enum vd_event event, uint32_t value);
#endif
