/* Offline/local observer contract. This is not a driver or hardware evidence.
 *
 * Caller must serialize begin, every event, and commit with drain/RTOS
 * decisions and all writers, through publication of the resulting decision.
 * Both fences must remain effective until ownership is settled. The producer
 * must deliver every relevant event, in order, exactly once; gaps, overflow,
 * lost exclusion, unknown state and restarts must be reported as failure.
 * Nothing here can detect an event that the producer conceals.
 *
 * boot/live must be independently confirmed outside messages and snapshots.
 * boot, batch and initial media/INIT generations must not be reused while
 * old events can exist; counter exhaustion fails closed. Generations identify
 * observations, not the physical identity of a card. A reset of this object
 * is permitted only with a newly confirmed full boot and stopped old work.
 *
 * Lifecycle: initialize a fresh drain/RTOS choice; select or cancel; begin;
 * feed a contiguous sequence starting at 1. WRITE_BEGIN/WRITE_OK describe
 * each logical write, while ATTEMPT_ERROR and INIT_START/INIT_OK expose
 * recovery independently (INIT_OK is not SD readiness). CLOSE_BATCH also
 * allows a known empty batch. Both fences, successful sync and a positive
 * no-dirty observation precede SD_BEGIN. SD_SAMPLE carries decoded,
 * validated observations, not raw commands. Each sample needs a nonzero
 * locally correlated operation ID and explicit successful completion for that
 * operation; a raw register value (including R1=0x900) is not completion.
 * Each independent command must have a fresh nonzero ID within the entire
 * (boot,batch) collection, including repeated CMD13 commands. IDs need not
 * be consecutive or increasing. Reuse fails closed, even non-adjacently.
 * The sole allowed shared ID is an immediately following SD_BUSY_END_MS
 * for the same SD_WRITE261 command; it may instead have its own fresh ID.
 * No other samples can share that command's ID. A bounded collection holds
 * at most 16 samples; IDs must not wrap or be recycled while old callbacks
 * for this batch can exist. The producer must prevent cross-batch collisions
 * being relabelled with a current boot/batch token.
 * The adapter must report missing, uncertain, timed-out or failed completion
 * as OBS_LOST or a non-OK sample. IDs and completion are producer assertions:
 * this component cannot independently authenticate or correlate hardware.
 * A subsequent write, INIT,
 * card change or uncertainty invalidates the batch. Commit passes the exact
 * trace and accounted result to the existing drain validator while still
 * serialized. There is deliberately no SD protocol validator here.
 *
 * The event token is the *pre-event* boot/batch/media/init/write generation.
 * Write generation increments on every successful logical write, INIT
 * generation at INIT_START. The producer must retain the token associated
 * with an asynchronous operation, not relabel an old callback as current.
 * For real integration, acquisition, loss detection, ordering, counters,
 * fences, sync and dirty evidence need independently verified adapters.
 */
#ifndef YI_SD_OBSERVER_H
#define YI_SD_OBSERVER_H

#include "boot-drain.h"

enum sd_observer_kind {
    OBS_WRITE_BEGIN, OBS_ATTEMPT_ERROR, OBS_INIT_START, OBS_INIT_OK,
    OBS_WRITE_OK, OBS_WRITE_FAILED, OBS_CLOSE_BATCH,
    OBS_LINUX_FENCED, OBS_RTOS_FENCED, OBS_SYNC_OK, OBS_DIRTY_CLEAR,
    OBS_SD_BEGIN, OBS_SD_SAMPLE, OBS_LOST, OBS_MEDIA_CHANGED,
    OBS_EXCLUSION_LOST, OBS_SYNC_FAILED, OBS_DIRTY_UNKNOWN
};

enum sd_observer_completion {
    OBS_COMPLETION_UNKNOWN, OBS_COMPLETION_OK, OBS_COMPLETION_FAILED
};

struct sd_observer_event {
    uint64_t boot, batch, seq, media, init, write;
    enum sd_observer_kind kind;
    /* WRITE_BEGIN: requested sectors; WRITE_OK: completed sectors.
     * SD_SAMPLE: a=enum sd_observation, b=decoded value. */
    uint64_t a, b;
    /* For SD_SAMPLE only: operation producing this evidence and its
     * confirmed completion. Zero/unknown/failed fail closed. */
    uint64_t evidence_id;
    enum sd_observer_completion completion;
};

struct sd_observer {
    struct drain *drain;
    struct rtos_link *rtos;
    uint64_t boot, batch, next, media, init, write;
    uint64_t requested, completed, pending;
    struct sd_trace trace;
    uint64_t evidence_ids[16];
    bool failed, committed, closed, writing, init_pending;
    bool linux_fenced, rtos_fenced, synced, clean, collecting;
};

bool sd_observer_begin(struct sd_observer *o, struct drain *d,
                       struct rtos_link *r, uint64_t live, uint64_t batch,
                       uint64_t media, uint64_t init);
bool sd_observer_event(struct sd_observer *o, uint64_t live,
                       const struct sd_observer_event *e);
enum action sd_observer_commit(struct sd_observer *o, uint64_t live,
                               struct frame *out);

#endif
