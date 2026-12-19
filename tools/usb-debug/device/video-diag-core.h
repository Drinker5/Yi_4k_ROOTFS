/* Portable offline model, not firmware integration or an on-wire ABI. */
#ifndef YI_VIDEO_DIAG_CORE_H
#define YI_VIDEO_DIAG_CORE_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define VD_CONFIG_MAX 32u
#define VD_EVENTS_MAX 16u
#define VD_SCHEMA_VERSION 1u
enum vd_access { VD_UNKNOWN, VD_BUSY, VD_READY };
enum vd_read_status { VD_DATA, VD_EOF, VD_ERROR, VD_MISSING };
typedef enum vd_read_status (*vd_reader)(void *, unsigned char *, size_t, size_t *);
/* V1 legacy means ALL. V2 level 1 is lifecycle, level 2 includes all. */
enum vd_level { VD_OFF, VD_LIFECYCLE, VD_ALL };
enum vd_event {
    VD_NEGOTIATION = 1, VD_SESSION_START, VD_SESSION_STOP,
    VD_SUBSCRIBE, VD_PRODUCER_REGISTER, VD_DESCRIPTOR_READY,
    VD_USB_SUBMIT, VD_USB_COMPLETE, VD_USB_ERROR,
    VD_QUEUE, VD_TIMEOUT, VD_LOSS
};
enum vd_outcome { VD_OUTCOME_UNKNOWN, VD_OUTCOME_OK, VD_OUTCOME_ERROR };
enum vd_descriptor { VD_DESC_UNKNOWN, VD_DESC_H264, VD_DESC_MJPEG };
enum vd_decision { VD_DECISION_UNKNOWN, VD_PRESTART_FAILURE, VD_PRODUCER_BUFFERS };
/* Sequence required, timestamp optionally available even when numerically zero.
 * descriptor/length are meaningful only for DESCRIPTOR_READY. */
struct vd_record {
    uint64_t sequence, timestamp;
    uint32_t length;
    uint8_t event, outcome, timestamp_known, descriptor, length_known;
};
struct vd_session {
    enum vd_level level;
    uint32_t build_id, session_id, lost;
    uint64_t last_sequence;
    bool has_sequence, incomplete;
    size_t count;
    struct vd_record records[VD_EVENTS_MAX];
};
/* Callback must be bounded and nonblocking and run outside realtime callbacks.
 * Caller serializes all operations, ensures access throughout config reading,
 * revokes on permission loss, and supplies non-sensitive metadata only. */
enum vd_level vd_config(vd_reader reader, void *ctx, enum vd_access access);
void vd_init(struct vd_session *s, enum vd_level level, enum vd_access access,
             uint32_t build_id, uint32_t session_id);
void vd_revoke(struct vd_session *s);
bool vd_emit(struct vd_session *s, const struct vd_record *record);
/* Both flags are independent caller attestations, not inferred from a timeout. */
enum vd_decision vd_classify(const struct vd_session *s, bool closed, bool capture_complete);
#endif
