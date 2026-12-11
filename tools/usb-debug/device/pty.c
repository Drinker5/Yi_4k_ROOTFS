/* Test backend only. No PHY writes, module calls or real gadget tty access.
 * The separate camera target never links this file or accepts a fixture. */
#define _GNU_SOURCE
#include "gate.h"
#include "transport.h"

#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/magic.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <sys/vfs.h>
#include <sys/utsname.h>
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

static int open_readonly(int dir, const char *path)
{
    int fd = openat(dir, path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd >= 0) {
        struct stat s;
        if (fstat(fd, &s) < 0 || !S_ISREG(s.st_mode)) {
            close(fd);
            return -1;
        }
    }
    return fd;
}

static bool usb_module(const char *s)
{
    return !strncmp(s, "usb", 3) || !strncmp(s, "g_", 2) ||
           !strncmp(s, "ehci_", 5) || !strncmp(s, "ohci_", 5) ||
           !strncmp(s, "xhci_", 5) || !strncmp(s, "dwc", 3) ||
           !strcmp(s, "ambarella_udc") || !strcmp(s, "libcomposite") ||
           !strcmp(s, "udc_core") || !strcmp(s, "u_serial") || !strcmp(s, "u_ether");
}

struct module_list {
    char names[512];
    bool ether, files, claimed;
};

static void add_module(struct module_list *m, const char *s)
{
    size_t n = strlen(m->names), len = strlen(s);
    if (n + !!n + len < sizeof m->names) {
        if (n)
            m->names[n++] = ',';
        memcpy(m->names + n, s, len + 1);
    }
}

static bool modules(int root, bool owned, struct module_list *m)
{
    int fd = open_readonly(root, "proc/modules");
    if (fd < 0)
        return false;
    FILE *f = fdopen(fd, "r");
    if (!f) {
        close(fd);
        return false;
    }
    char line[256];
    bool continued = false, serial_seen = false;
    while (fgets(line, sizeof line, f)) {
        bool first = !continued;
        continued = !strchr(line, '\n') && !feof(f);
        if (!first)
            continue;
        size_t n = strcspn(line, " \t\r\n");
        if (!n || n >= 64 ||
            strspn(line, "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_") != n)
            continue;
        line[n] = 0;
        m->ether |= !strcmp(line, "g_ether");
        m->files |= !strcmp(line, "g_mass_storage") || !strcmp(line, "g_acm_ms");
        m->claimed |= !strncmp(line, "g_", 2);
        serial_seen |= !strcmp(line, "g_serial");
        if (usb_module(line))
            add_module(m, line);
    }
    bool ok = !ferror(f);
    fclose(f);
    if (ok && owned && !serial_seen)
        add_module(m, "g_serial");
    return ok;
}

/* Bound the attribute size and omit multiline/nonprintable values. */
static bool attr(int dir, const char *path, char value[129])
{
    int fd = open_readonly(dir, path);
    if (fd < 0)
        return false;
    ssize_t n = read(fd, value, 129);
    close(fd);
    if (n <= 0 || n >= 129)
        return false;
    while (n && (value[n - 1] == '\r' || value[n - 1] == '\n'))
        --n;
    if (!n)
        return false;
    for (ssize_t i = 0; i < n; ++i)
        if (value[i] < ' ' || value[i] > '~' || value[i] == ';')
            return false;
    value[n] = 0;
    return true;
}

static bool telemetry_value(const char *s)
{
    if (!*s)
        return false;
    for (; *s; ++s)
        if (*s < ' ' || *s > '~' || *s == ';')
            return false;
    return true;
}

static void append(char *buf, size_t cap, const char *key, const char *value)
{
    size_t n = strlen(buf);
    if (n + (n != 0) + strlen(key) + 1 + strlen(value) + 1 <= cap)
        snprintf(buf + n, cap - n, "%s%s=%s", n ? ";" : "", key, value);
}

static int one_udc(int root)
{
    int fd = openat(root, "sys/class/udc", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    if (fd < 0)
        return -1;
    DIR *d = fdopendir(fd);
    if (!d) {
        close(fd);
        return -1;
    }
    int selected = -1;
    bool one = false;
    struct dirent *entry;
    errno = 0;
    while ((entry = readdir(d))) {
        if (!strcmp(entry->d_name, ".") || !strcmp(entry->d_name, ".."))
            continue;
        if (one) {
            if (selected >= 0)
                close(selected);
            selected = -1;
            break;
        }
        one = true;
        selected = openat(fd, entry->d_name, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
        errno = 0;
    }
    if (!entry && errno && selected >= 0) {
        close(selected);
        selected = -1;
    }
    closedir(d);
    return selected;
}

static void status_fields(void *ctx, bool kernel, char *out, size_t cap)
{
    int root = *(int *)ctx;
    if (kernel) {
        struct utsname u;
        append(out, cap, "kernel",
               uname(&u) == 0 && telemetry_value(u.release) ? u.release : "unavailable");
    }
    struct module_list m = {0};
    bool ok = modules(root, true, &m);
    append(out, cap, "modules", !ok ? "unavailable" : m.names[0] ? m.names : "none");

    char value[129];
    if (attr(root, "proc/ambarella/usbphy0", value))
        append(out, cap, "phy.mode", value);
    int udc = one_udc(root);
    if (udc >= 0) {
        static const char *const fields[] = {
            "state", "function", "current_speed", "maximum_speed", "is_otg"
        };
        for (size_t i = 0; i < sizeof fields / sizeof fields[0]; ++i) {
            if (!attr(udc, fields[i], value))
                continue;
            char key[64];
            snprintf(key, sizeof key, "udc.%s", fields[i]);
            append(out, cap, key, value);
        }
        close(udc);
    }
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
    struct module_list m = {0};
    if (!modules(root, false, &m))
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
        enum debug_link_result link = debug_serve(fd, status_fields, &root, &interrupted);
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
