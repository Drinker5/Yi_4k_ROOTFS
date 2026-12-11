#ifndef YI_DEBUG_GATE_H
#define YI_DEBUG_GATE_H

#include <stdio.h>

enum {
    DEBUG_BAD_MARKER = 10,
    DEBUG_ALREADY_RUNNING,
    DEBUG_OWNERSHIP_UNVERIFIED,
    DEBUG_FILES_ACTIVE,
    DEBUG_ETHER_ACTIVE,
    DEBUG_UDC_BUSY,
    DEBUG_MODULE_FAILED,
    DEBUG_TTY_MISSING,
    DEBUG_LOCAL_ERROR
};

static inline int debug_result(int code, const char *reason)
{
    fprintf(stderr, "yi-usb-debug: %s\n", reason);
    return code;
}

/* 1 present and valid; 0 absent; -1 invalid/inaccessible. */
int debug_marker(int dir, const char *path);

#endif
