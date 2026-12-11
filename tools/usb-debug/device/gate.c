#define _POSIX_C_SOURCE 200809L
#include "gate.h"

#include <errno.h>
#include <fcntl.h>
#include <sys/stat.h>

int debug_marker(int dir, const char *path)
{
    struct stat s;
    if (fstatat(dir, path, &s, AT_SYMLINK_NOFOLLOW) < 0)
        return errno == ENOENT ? 0 : -1;
    return S_ISREG(s.st_mode) && s.st_size == 0 ? 1 : -1;
}
