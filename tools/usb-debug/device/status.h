#ifndef YI_DEBUG_STATUS_H
#define YI_DEBUG_STATUS_H

#include <stdbool.h>
#include <stddef.h>

struct debug_module_list {
    char names[512];
    bool ether, files, claimed;
};

struct debug_status {
    int root;
    bool emulate_serial;  /* Only the PTY fixture simulates ownership. */
};

bool debug_read_modules(int root, bool emulate_serial, struct debug_module_list *m);
void debug_status_fields(void *ctx, bool kernel, char *out, size_t cap);

#endif
