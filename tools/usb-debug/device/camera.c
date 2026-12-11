/* Deliberately non-binding: the release has no confirmed ownership contract
 * between Linux, the stock Files implementation and the PHY/UDC. */
#define _POSIX_C_SOURCE 200809L
#include "gate.h"

#include <fcntl.h>
#include <linux/magic.h>
#include <sys/vfs.h>
#include <unistd.h>

int main(int argc, char **argv)
{
    (void)argv;
    if (argc != 1)
        return debug_result(DEBUG_LOCAL_ERROR, "no arguments accepted");
    int ram = open("/tmp", O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (ram < 0)
        return debug_result(DEBUG_LOCAL_ERROR, "cannot open RAM directory");
    struct statfs fs;
    int rc = fstatfs(ram, &fs);
    if (rc < 0 || fs.f_type != TMPFS_MAGIC) {
        close(ram);
        return debug_result(DEBUG_LOCAL_ERROR, "RAM directory is not tmpfs");
    }
    int mark = debug_marker(ram, "yi-usb-debug.enable");
    close(ram);
    if (mark == 0)
        return 0;
    if (mark < 0)
        return debug_result(DEBUG_BAD_MARKER, "bad-marker");
    return debug_result(DEBUG_OWNERSHIP_UNVERIFIED, "owner_unknown");
}
