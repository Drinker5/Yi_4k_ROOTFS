/* Test backend only. No PHY writes, module calls or real gadget tty access.
 * The separate camera target never links this file or accepts a fixture. */
#define _GNU_SOURCE
#include "gate.h"
#include "transport.h"
#include "status.h"

#include <errno.h>
#include <fcntl.h>
#include <linux/magic.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <sys/vfs.h>
#include <time.h>
#include <unistd.h>

static volatile sig_atomic_t interrupted;
static const char owned_name[] = "owned-serial";

static void on_signal(int signo)
{
    (void)signo;
    interrupted = 1;
}

static bool exists(int root, const char *path)
{
    struct stat s;
    return fstatat(root, path, &s, AT_SYMLINK_NOFOLLOW) == 0 || errno != ENOENT;
}

static int open_test_tty(int root, const char *fixed_target)
{
    char link[64];
    const char *target = fixed_target;
    if (!target) {
        ssize_t n = readlinkat(root, "dev/ttyGS0", link, sizeof link - 1);
        if (n <= 9 || n >= (ssize_t)sizeof link - 1)
            return -1;
        link[n] = 0;
        target = link;
    }
    if (strncmp(target, "/dev/pts/", 9) ||
        !target[9] || target[9 + strspn(target + 9, "0123456789")])
        return -1;
    int fd = open(target, O_RDWR | O_NONBLOCK | O_NOCTTY | O_CLOEXEC | O_NOFOLLOW);
    if (fd >= 0 && debug_configure_tty(fd) < 0) {
        close(fd);
        return -1;
    }
    return fd;
}

static void retry_pause(void)
{
    const struct timespec delay = {0, 100000000};
    if (!interrupted)
        nanosleep(&delay, NULL);
}

/* Keep the owned inode open until release; do not remove a replacement in
 * the test fixture. Normal fixture writers serialize via the directory lock. */
static bool release_claim(int root, int owned)
{
    struct stat expected, current;
    if (fstat(owned, &expected) < 0)
        return false;
    if (fstatat(root, owned_name, &current, AT_SYMLINK_NOFOLLOW) < 0)
        return errno == ENOENT;
    return expected.st_dev == current.st_dev && expected.st_ino == current.st_ino &&
           unlinkat(root, owned_name, 0) == 0;
}

static int run_fixture(int root, const char *fixed_target)
{
    int mark = debug_marker(root, "enable");
    if (!mark)
        return 0;
    if (mark < 0)
        return debug_result(DEBUG_BAD_MARKER, "bad-marker");
    if (flock(root, LOCK_EX | LOCK_NB) < 0)
        return errno == EWOULDBLOCK ? debug_result(DEBUG_ALREADY_RUNNING, "already-running")
                                   : debug_result(DEBUG_LOCAL_ERROR, "fixture-lock-failed");
    if (exists(root, "files-active"))
        return debug_result(DEBUG_FILES_ACTIVE, "files-active");
    struct debug_module_list m = {0};
    if (!debug_read_modules(root, false, &m))
        return debug_result(DEBUG_OWNERSHIP_UNVERIFIED, "modules-unavailable");
    if (m.files)
        return debug_result(DEBUG_FILES_ACTIVE, "files-active");
    if (m.ether)
        return debug_result(DEBUG_ETHER_ACTIVE, "g_ether-active");
    if (m.claimed || exists(root, "udc-busy") || exists(root, owned_name))
        return debug_result(DEBUG_UDC_BUSY, "udc-busy");
    if (interrupted)
        return debug_result(0, "interrupted");
    if (exists(root, "module-fail"))
        return debug_result(DEBUG_MODULE_FAILED, "module-failed");
    int owned = openat(root, owned_name, O_WRONLY | O_CLOEXEC | O_NOFOLLOW |
                       O_CREAT | O_EXCL, 0600);
    if (owned < 0)
        return debug_result(DEBUG_MODULE_FAILED, "module-claim-failed");

    int result = 0;
    const char *reason = "interrupted";
    bool started = false;
    unsigned attempts = 0;
    struct debug_status status = {.root = root, .emulate_serial = true};
    while (!interrupted) {
        int fd = open_test_tty(root, fixed_target);
        if (fd < 0) {
            if (!started && ++attempts == 10) {
                result = DEBUG_TTY_MISSING;
                reason = "ttyGS0-unavailable";
                break;
            }
            retry_pause();
            continue;
        }
        started = true;
        debug_result(0, "ready");
        enum debug_link_result link =
            debug_serve(fd, fd, debug_status_fields, NULL, &status, &interrupted);
        close(fd);
        if (link == DEBUG_LINK_STOP) {
            reason = "stopped";
            break;
        }
        if (link == DEBUG_LINK_INTERRUPTED)
            break;
        if (fixed_target) {
            reason = "disconnected";
            break;
        }
        debug_result(0, "disconnected");
        retry_pause();
    }
    bool released = release_claim(root, owned);
    close(owned);
    if (!released)
        return debug_result(DEBUG_LOCAL_ERROR, "module-release-failed");
    return debug_result(result, reason);
}

int main(int argc, char **argv)
{
    if ((argc != 2 && argc != 3) || strncmp(argv[1], "/dev/shm/", 9))
        return debug_result(DEBUG_LOCAL_ERROR, "expected private /dev/shm fixture");
    const char *name = argv[1] + 9;
    if (!name[0] || strchr(name, '/') || !strcmp(name, ".") || !strcmp(name, ".."))
        return debug_result(DEBUG_LOCAL_ERROR, "expected private /dev/shm fixture");
    int root = open(argv[1], O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (root < 0)
        return debug_result(DEBUG_LOCAL_ERROR, "cannot open fixture");
    struct stat s;
    struct statfs fs;
    struct sigaction action = {.sa_handler = on_signal};
    sigemptyset(&action.sa_mask);
    int rc;
    if (fstat(root, &s) < 0 || (s.st_mode & 0777) != 0700 || s.st_uid != geteuid() ||
        fstatfs(root, &fs) < 0 || fs.f_type != TMPFS_MAGIC ||
        sigaction(SIGTERM, &action, NULL) < 0 || sigaction(SIGINT, &action, NULL) < 0)
        rc = debug_result(DEBUG_LOCAL_ERROR, "invalid fixture or signal setup failed");
    else
        rc = run_fixture(root, argc == 3 ? argv[2] : NULL);
    close(root);
    return rc;
}
