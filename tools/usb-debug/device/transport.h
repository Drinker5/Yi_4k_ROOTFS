#ifndef YI_DEBUG_TRANSPORT_H
#define YI_DEBUG_TRANSPORT_H

#include <stdbool.h>
#include <stddef.h>
#include <signal.h>

int debug_configure_tty(int fd);
enum debug_link_result { DEBUG_LINK_LOST, DEBUG_LINK_STOP, DEBUG_LINK_INTERRUPTED };
typedef void (*debug_telemetry)(void *, bool kernel, char *, size_t);
typedef bool (*debug_continue)(void *);
/* Both descriptors must be nonblocking; identical descriptors denote a tty. */
enum debug_link_result debug_serve(int in, int out, debug_telemetry, debug_continue, void *,
                                  const volatile sig_atomic_t *interrupted);

#endif
