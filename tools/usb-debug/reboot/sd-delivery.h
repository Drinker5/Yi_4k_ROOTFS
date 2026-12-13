/* Offline POSIX delivery experiment, NOT a camera adapter or hardware proof.
 *
 * A trusted, complete producer enters before beginning the operation that may
 * emit events, and leaves only after registering and publishing all of them.
 * Entry is accounted even before the first reservation. Existing producers
 * may finish after admission closes; no new producer may enter. reserve
 * assigns seq while holding mu, before publication, and accounts for the live
 * reservation. Each ticket is single-use.
 * Producers must preserve actual event order, origin and command completion;
 * neither this component nor a watermark detects unregistered/hidden work.
 * A bounded source journal retains registered semantic fields until delivery;
 * delivery must equal those fields, with no struct-padding comparison.
 *
 * Close admission, wait for ALL reserved publishers to finish, then obtain
 * the independent source watermark. Its lifetime and origin are bound to
 * boot, batch and source generations; do not relabel old callbacks. Deliver
 * every queued event in order; an empty queue is NOT a completion signal.
 * Only receive_watermark plus observer.next-1 == last permits commit.
 * Expiry is an explicit caller-supplied event, not an internal clock.
 *
 * Dangerous events and loss of exclusion must remain observable until the
 * decision. The adapter MUST call sd_delivery_fault synchronously under this
 * serialization domain, including after admission closes. All producers,
 * RTOS decisions, fences, boot identity and the final commit must obey the
 * same lock/exclusion contract; no physical lock or event coverage is proved.
 * Commit serializes the local drain handoff and any resulting irreversible
 * choice under mu. DELIVERY_OK/committed means the local drain accepted the
 * result, not necessarily that an owner has been chosen: NONE/UNDECIDED may
 * persist while READY is delayed. Keep fences, admission closure and danger
 * monitoring in force through the eventual owner decision. Serialize later
 * RTOS decisions (including READY) with this same mutex. A subsequent fault
 * cannot recall an already published decision. This prototype does not
 * send YIB1, issue SD commands, or establish a real common reboot.
 * commit always sets a non-NULL action to NONE on WAIT or FAIL; out frame
 * contents are meaningful only when the returned action is SEND_GRANT.
 */
#ifndef YI_SD_DELIVERY_H
#define YI_SD_DELIVERY_H

#include "sd-observer.h"
#include <pthread.h>

#define SD_DELIVERY_CAP 4
#define SD_DELIVERY_JOURNAL_CAP 32
enum sd_delivery_status { DELIVERY_FAIL, DELIVERY_WAIT, DELIVERY_OK };

struct sd_delivery_ticket {
    unsigned slot;
    uint64_t seq;
};
struct sd_delivery_producer { unsigned slot; uint64_t id; };
struct sd_delivery_mark {
    uint64_t boot, batch, media, init, write, last;
};
struct sd_delivery {
    pthread_mutex_t mu;
    struct sd_observer observer;
    struct drain *drain;
    struct rtos_link *rtos;
    uint64_t boot, batch, media, init, write, last;
    struct sd_observer_event queue[SD_DELIVERY_CAP];
    struct sd_observer_event reservations[SD_DELIVERY_CAP];
    uint64_t reservation_owner[SD_DELIVERY_CAP];
    uint64_t producers[SD_DELIVERY_CAP], producer_next;
    struct sd_observer_event journal[SD_DELIVERY_JOURNAL_CAP];
    bool taken[SD_DELIVERY_JOURNAL_CAP];
    unsigned head, count, active, producer_count;
    bool closed, failed, sealed, mark_received, committed;
    struct sd_delivery_mark mark;
};

bool sd_delivery_init(struct sd_delivery *d, struct drain *drain,
                      struct rtos_link *rtos, uint64_t boot, uint64_t batch,
                      uint64_t media, uint64_t init);
void sd_delivery_destroy(struct sd_delivery *d);
/* Enter and capture a token before starting the operation, not when its
 * callback arrives. The caller adds kind/payload/completion and reserve checks
 * the original boot/batch/generations, attaching seq at registration. */
enum sd_delivery_status sd_delivery_enter(struct sd_delivery *d,
    struct sd_delivery_producer *producer, struct sd_observer_event *e);
enum sd_delivery_status sd_delivery_leave(struct sd_delivery *d,
    const struct sd_delivery_producer *producer);
enum sd_delivery_status sd_delivery_reserve(struct sd_delivery *d,
    const struct sd_delivery_producer *producer,
    const struct sd_observer_event *e, struct sd_delivery_ticket *ticket);
enum sd_delivery_status sd_delivery_publish(struct sd_delivery *d,
                                             const struct sd_delivery_ticket *t);
enum sd_delivery_status sd_delivery_close(struct sd_delivery *d);
enum sd_delivery_status sd_delivery_seal(struct sd_delivery *d,
                                         struct sd_delivery_mark *mark);
enum sd_delivery_status sd_delivery_accept_mark(struct sd_delivery *d,
    const struct sd_delivery_mark *mark);
/* take and observe are separate so a test can model loss/delay in transit. */
enum sd_delivery_status sd_delivery_take(struct sd_delivery *d,
                                        struct sd_observer_event *e);
enum sd_delivery_status sd_delivery_observe(struct sd_delivery *d,
    const struct sd_observer_event *e);
enum sd_delivery_status sd_delivery_commit(struct sd_delivery *d,
                                            struct frame *out, enum action *action);
void sd_delivery_fault(struct sd_delivery *d);
void sd_delivery_expire(struct sd_delivery *d);

#endif
