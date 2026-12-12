/* Offline 19з datagram model. The link never establishes the boot ID. */
#ifndef YI_BOOT_LINK_H
#define YI_BOOT_LINK_H

#include "boot-choice.h"
#include <stddef.h>

struct frame { uint8_t data[16]; };
struct rtos_link { struct arbiter choice; bool hello_sent; };
struct linux_link { struct receiver choice; bool hello; };

/*
 * See boot-choice.h for lifetime and serialization requirements.
 * Only SEND_* publishes out. NULL models no TX buffer; a committed
 * decision stands even when a GRANT cannot be queued.
 */
enum action rtos_tick(struct rtos_link *r, uint64_t live, struct frame *out);
enum action rtos_local(struct rtos_link *r, uint64_t live, uint64_t origin,
                       enum boot_event event, struct frame *out);
enum action rtos_rx(struct rtos_link *r, uint64_t live, const void *data,
                    size_t len, struct frame *out);
/* Losing local readiness after announcing it stops this receiver. */
enum action linux_tick(struct linux_link *l, uint64_t live, bool prepared, struct frame *out);
enum action linux_rx(struct linux_link *l, uint64_t live, const void *data, size_t len);

#endif
