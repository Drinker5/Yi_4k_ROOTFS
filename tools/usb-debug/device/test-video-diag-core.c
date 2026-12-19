#include "video-diag-core.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define CHECK(x) do { if (!(x)) { fprintf(stderr, "FAIL %d: %s\n", __LINE__, #x); exit(1); } } while (0)
/* Existing tests attest complete capture separately from window closure. */
#define classify(s, closed) vd_classify((s), (closed), true)
struct input { const unsigned char *data; size_t len, pos, chunk; enum vd_read_status end; unsigned calls; };
static enum vd_read_status read_input(void *p, unsigned char *out, size_t cap, size_t *n)
{
    struct input *in = p; size_t remaining = in->len - in->pos;
    ++in->calls; *n = 0;
    if (!remaining) return in->end;
    *n = remaining < in->chunk ? remaining : in->chunk;
    if (*n > cap) *n = cap;
    memcpy(out, in->data + in->pos, *n); in->pos += *n;
    return VD_DATA;
}
static enum vd_level config(const unsigned char *p, size_t n, size_t chunk,
                            enum vd_read_status end, enum vd_access access, unsigned *calls)
{
    struct input in = {p, n, 0, chunk, end, 0};
    enum vd_level result = vd_config(read_input, &in, access);
    *calls = in.calls; return result;
}
struct fault { enum vd_read_status status; size_t reported; unsigned calls; };
static enum vd_read_status faulty(void *p, unsigned char *out, size_t cap, size_t *n)
{
    struct fault *f = p; (void)out; ++f->calls;
    *n = f->reported == SIZE_MAX ? cap + 1 : f->reported; return f->status;
}
static struct vd_record rec(uint8_t event, uint8_t outcome, uint64_t seq)
{
    struct vd_record r = {0}; r.event = event; r.outcome = outcome; r.sequence = seq; return r;
}
static void check_records(const struct vd_session *s)
{
    CHECK(s->count == VD_EVENTS_MAX);
    for (unsigned i = 0; i < VD_EVENTS_MAX; ++i) {
        CHECK(s->records[i].event == VD_QUEUE);
        CHECK(s->records[i].sequence == i);
    }
}
int main(void)
{
    static const unsigned char v1[] = {118,105,100,101,111,95,100,105,97,103,61,49,10};
    static const unsigned char v2a[] = {118,105,100,101,111,95,100,105,97,103,61,50,58,49,10};
    static const unsigned char v2b[] = {118,105,100,101,111,95,100,105,97,103,61,50,58,50,10};
    unsigned char bad[VD_CONFIG_MAX + 1]; unsigned calls;
    struct fault f; struct vd_session s; struct vd_record r;
    CHECK(config(v1,sizeof v1,1,VD_EOF,VD_READY,&calls) == VD_ALL && calls == sizeof v1 + 1);
    CHECK(config(v2a,sizeof v2a,2,VD_EOF,VD_READY,&calls) == VD_LIFECYCLE);
    CHECK(config(v2b,sizeof v2b,2,VD_EOF,VD_READY,&calls) == VD_ALL);
    CHECK(vd_config(NULL,NULL,VD_READY) == VD_OFF);
    for (size_t i = 0; i < sizeof v2b; ++i) {
        memcpy(bad,v2b,sizeof v2b); bad[i] ^= 0x80;
        CHECK(config(bad,sizeof v2b,2,VD_EOF,VD_READY,&calls) == VD_OFF);
    }
    memcpy(bad,v2b,sizeof v2b); bad[13] = 0x33;
    CHECK(config(bad,sizeof v2b,2,VD_EOF,VD_READY,&calls) == VD_OFF);
    CHECK(config(v2b,0,1,VD_MISSING,VD_READY,&calls) == VD_OFF);
    CHECK(config(v2b,5,2,VD_ERROR,VD_READY,&calls) == VD_OFF);
    CHECK(config(v2b,sizeof v2b,2,VD_ERROR,VD_READY,&calls) == VD_OFF);
    CHECK(config(v2b,sizeof v2b-1,2,VD_EOF,VD_READY,&calls) == VD_OFF);
    memset(bad,0x78,sizeof bad);
    CHECK(config(bad,32,1,VD_EOF,VD_READY,&calls) == VD_OFF && calls == 33);
    CHECK(config(bad,33,1,VD_EOF,VD_READY,&calls) == VD_OFF && calls == 33);
    CHECK(config(v2b,sizeof v2b,1,VD_EOF,VD_BUSY,&calls) == VD_OFF && !calls);
    CHECK(config(v2b,sizeof v2b,1,VD_EOF,VD_UNKNOWN,&calls) == VD_OFF && !calls);
    f = (struct fault){(enum vd_read_status)99,0,0}; CHECK(vd_config(faulty,&f,VD_READY) == VD_OFF && f.calls == 1);
    f = (struct fault){VD_DATA,0,0}; CHECK(vd_config(faulty,&f,VD_READY) == VD_OFF && f.calls == 1);
    f = (struct fault){VD_EOF,1,0}; CHECK(vd_config(faulty,&f,VD_READY) == VD_OFF && f.calls == 1);
    f = (struct fault){VD_DATA,SIZE_MAX,0}; CHECK(vd_config(faulty,&f,VD_READY) == VD_OFF && f.calls == 1);
    CHECK(sizeof s.records / sizeof s.records[0] == 16);
    vd_init(&s,VD_ALL,VD_READY,1,0); CHECK(s.level == VD_OFF);
    vd_init(&s,VD_ALL,VD_READY,0,1); CHECK(s.level == VD_OFF);
    vd_init(&s,VD_ALL,VD_BUSY,1,2); CHECK(s.level == VD_OFF);
    vd_init(&s,(enum vd_level)99,VD_READY,1,2); CHECK(s.level == VD_OFF);
    vd_init(&s,VD_ALL,VD_READY,1,2);
    for (unsigned i=VD_NEGOTIATION;i<=VD_LOSS;++i) {
        r=rec((uint8_t)i,VD_OUTCOME_OK,i);
        CHECK(vd_emit(&s,&r));
    }
    CHECK(s.count == VD_LOSS);
    vd_init(&s,VD_LIFECYCLE,VD_READY,1,2);
    r=rec(VD_QUEUE,VD_OUTCOME_OK,0); CHECK(!vd_emit(&s,&r) && !s.has_sequence);
    r=rec(VD_NEGOTIATION,VD_OUTCOME_OK,0); CHECK(vd_emit(&s,&r));
    CHECK(!vd_emit(&s,&r));
    CHECK(classify(&s,true) == VD_DECISION_UNKNOWN);
    vd_init(&s,VD_ALL,VD_READY,1,2);
    r=rec(VD_DESCRIPTOR_READY,VD_OUTCOME_UNKNOWN,0);
    CHECK(vd_emit(&s,&r)); CHECK(!s.records[0].timestamp_known && !s.records[0].length_known);
    r.sequence=1; r.timestamp_known=1; r.length_known=1;
    CHECK(vd_emit(&s,&r)); CHECK(s.records[1].timestamp_known && s.records[1].timestamp == 0 && s.records[1].length_known && s.records[1].length == 0);
    r.sequence=2; r.timestamp_known=0; r.timestamp=1; CHECK(!vd_emit(&s,&r));
    r=rec(VD_QUEUE,VD_OUTCOME_OK,2); r.length_known=1; CHECK(!vd_emit(&s,&r));
    vd_init(&s,VD_ALL,VD_READY,1,2);
    for (unsigned i=0;i<VD_EVENTS_MAX;++i) { r=rec(VD_QUEUE,VD_OUTCOME_OK,i); CHECK(vd_emit(&s,&r)); }
    check_records(&s);
    r.sequence=16; CHECK(!vd_emit(&s,&r) && s.lost == 1 && s.last_sequence == 16);
    CHECK(!vd_emit(&s,&r) && s.lost == 1);
    check_records(&s); s.lost=UINT32_MAX-1; r.sequence=17;
    CHECK(!vd_emit(&s,&r) && s.lost == UINT32_MAX);
    r.sequence=18; CHECK(!vd_emit(&s,&r) && s.lost == UINT32_MAX); check_records(&s);
    vd_revoke(&s); r.sequence=19; CHECK(!vd_emit(&s,&r) && s.last_sequence == 18);

    /* Synthetic decision traces: no claim about real camera or host receipt. */
    vd_init(&s,VD_ALL,VD_READY,1,2);
    r=rec(VD_NEGOTIATION,VD_OUTCOME_ERROR,1); CHECK(vd_emit(&s,&r));
    CHECK(classify(&s,true) == VD_PRESTART_FAILURE);
    CHECK(classify(&s,false) == VD_DECISION_UNKNOWN);
    CHECK(vd_classify(&s,true,false) == VD_DECISION_UNKNOWN);
    vd_init(&s,VD_ALL,VD_READY,1,2);
    r=rec(VD_NEGOTIATION,VD_OUTCOME_OK,1); CHECK(vd_emit(&s,&r));
    r=rec(VD_SESSION_START,VD_OUTCOME_ERROR,2); CHECK(vd_emit(&s,&r));
    CHECK(classify(&s,true) == VD_PRESTART_FAILURE);
    vd_init(&s,VD_ALL,VD_READY,1,2);
    r=rec(VD_NEGOTIATION,VD_OUTCOME_OK,1); CHECK(vd_emit(&s,&r));
    r=rec(VD_SESSION_START,VD_OUTCOME_OK,2); CHECK(vd_emit(&s,&r));
    CHECK(classify(&s,true) == VD_DECISION_UNKNOWN);
    r=rec(VD_SUBSCRIBE,VD_OUTCOME_OK,3); CHECK(vd_emit(&s,&r));
    CHECK(classify(&s,true) == VD_PRODUCER_BUFFERS);
    r=rec(VD_LOSS,VD_OUTCOME_OK,4); CHECK(vd_emit(&s,&r));
    CHECK(classify(&s,true) == VD_DECISION_UNKNOWN);
    --s.count; s.last_sequence=3;
    s.records[2].outcome=VD_OUTCOME_UNKNOWN; CHECK(classify(&s,true) == VD_DECISION_UNKNOWN);
    s.records[2].outcome=VD_OUTCOME_OK; s.lost=1;
    CHECK(classify(&s,true) == VD_DECISION_UNKNOWN); s.lost=0;
    r=rec(VD_USB_SUBMIT,VD_OUTCOME_OK,4); CHECK(vd_emit(&s,&r));
    r=rec(VD_USB_COMPLETE,VD_OUTCOME_OK,5); CHECK(vd_emit(&s,&r));
    CHECK(classify(&s,true) == VD_DECISION_UNKNOWN);
    r=rec(VD_DESCRIPTOR_READY,VD_OUTCOME_OK,6); r.descriptor=VD_DESC_H264; r.length_known=1; r.length=100;
    CHECK(vd_emit(&s,&r)); CHECK(classify(&s,true) == VD_DECISION_UNKNOWN);
    s.records[5].outcome=VD_OUTCOME_UNKNOWN; CHECK(classify(&s,true) == VD_DECISION_UNKNOWN);
    /* Review P2: completion before negative negotiation is contradictory. */
    vd_init(&s,VD_ALL,VD_READY,1,2);
    r=rec(VD_USB_COMPLETE,VD_OUTCOME_OK,1); CHECK(vd_emit(&s,&r));
    r=rec(VD_NEGOTIATION,VD_OUTCOME_ERROR,2); CHECK(vd_emit(&s,&r));
    CHECK(classify(&s,true) == VD_DECISION_UNKNOWN);
    /* Review P3: duplicate sequence hides a descriptor without sticky state. */
    vd_init(&s,VD_ALL,VD_READY,1,2);
    r=rec(VD_NEGOTIATION,VD_OUTCOME_OK,1); CHECK(vd_emit(&s,&r));
    r=rec(VD_SESSION_START,VD_OUTCOME_OK,2); CHECK(vd_emit(&s,&r));
    r=rec(VD_SUBSCRIBE,VD_OUTCOME_OK,3); CHECK(vd_emit(&s,&r));
    r=rec(VD_DESCRIPTOR_READY,VD_OUTCOME_OK,3); CHECK(!vd_emit(&s,&r));
    CHECK(s.incomplete && classify(&s,true) == VD_DECISION_UNKNOWN);
    /* Every invalid field and null input latches incomplete. */
    for (unsigned i=0;i<8;++i) {
        vd_init(&s,VD_ALL,VD_READY,1,2);
        r=rec(VD_QUEUE,VD_OUTCOME_OK,1);
        switch (i) {
        case 0: r.event=255; break;
        case 1: r.outcome=255; break;
        case 2: r.timestamp_known=2; break;
        case 3: r.length_known=2; break;
        case 4: r.descriptor=255; break;
        case 5: r.timestamp=1; break;
        case 6: r.length=1; break;
        default: r.descriptor=VD_DESC_H264; break;
        }
        CHECK(!vd_emit(&s,&r) && s.incomplete);
        CHECK(classify(&s,true) == VD_DECISION_UNKNOWN);
    }
    vd_init(&s,VD_ALL,VD_READY,1,2);
    CHECK(!vd_emit(&s,NULL) && s.incomplete);
    /* Required event duplicates, reordering, stop and gaps. */
    for (unsigned mode=0;mode<4;++mode) {
        vd_init(&s,VD_ALL,VD_READY,1,2);
        r=rec(mode==1 ? VD_SESSION_START : VD_NEGOTIATION,VD_OUTCOME_OK,1); CHECK(vd_emit(&s,&r));
        r=rec(mode==0 ? VD_NEGOTIATION : VD_SESSION_START,VD_OUTCOME_OK,3); CHECK(vd_emit(&s,&r));
        r=rec(mode==2 ? VD_SESSION_STOP : VD_SUBSCRIBE,VD_OUTCOME_OK,7); CHECK(vd_emit(&s,&r));
        CHECK(classify(&s,true) == (mode==3 ? VD_PRODUCER_BUFFERS : VD_DECISION_UNKNOWN));
    }
    puts("PASS video-diag schema, filters, loss, synthetic decisions"); return 0;
}
