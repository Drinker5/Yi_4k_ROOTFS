/* Offline 19zh model, not an adapter for RTOS or Linux. No device I/O. */
#ifndef YI_BOOT_CHOICE_H
#define YI_BOOT_CHOICE_H

#include <stdbool.h>
#include <stdint.h>

enum boot_event {
    REQUEST_RNDIS,  /* RTOS sampled a valid selection once */
    USE_FILES,      /* missing/invalid selection, timeout, or failure */
    RELEASED,       /* selection closed, card drained and new I/O fenced */
    LINUX_READY     /* Linux prepared without touching USB or the card */
};

enum action { NONE, START_FILES, SEND_GRANT, SEND_READY, START_LINUX_USB, SEND_HELLO };
enum owner { UNDECIDED, FILES, LINUX_USB };

struct arbiter {
    uint64_t boot;
    enum owner owner;
    bool requested, fallback, released, ready;
};

struct receiver {
    uint64_t boot;
    enum { WAITING, PREPARED, STARTED, STOPPED } state;
};

/*
 * Only a confirmed full reset of both sides with drained hardware permits
 * fresh zero-initialized states with .boot set to the same new nonzero ID.
 * Serialize transitions on each side. 'live' is checked independently of
 * RAM/snapshot and messages, and becomes zero on lost continuity.
 * A local event carries the generation of its originating operation.
 */
bool arbiter_current(struct arbiter *a, uint64_t live);
bool receiver_current(struct receiver *r, uint64_t live);
enum action decide(struct arbiter *a, uint64_t live, uint64_t origin, enum boot_event event);
enum action prepare(struct receiver *r, uint64_t live);
enum action receive_grant(struct receiver *r, uint64_t live, uint64_t origin);
void stop_receiver(struct receiver *r);

#endif
