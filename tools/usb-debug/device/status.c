#define _GNU_SOURCE
#include "status.h"

#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/utsname.h>
#include <unistd.h>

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

static void add_module(struct debug_module_list *m, const char *s)
{
    size_t n = strlen(m->names), len = strlen(s);
    if (n + !!n + len < sizeof m->names) {
        if (n)
            m->names[n++] = ',';
        memcpy(m->names + n, s, len + 1);
    }
}

bool debug_read_modules(int root, bool emulate_serial, struct debug_module_list *m)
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
    if (ok && emulate_serial && !serial_seen)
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

void debug_status_fields(void *ctx, bool kernel, char *out, size_t cap)
{
    const struct debug_status *status = ctx;
    int root = status->root;
    if (kernel) {
        struct utsname u;
        append(out, cap, "kernel",
               uname(&u) == 0 && telemetry_value(u.release) ? u.release : "unavailable");
    }
    struct debug_module_list m = {0};
    bool ok = debug_read_modules(root, status->emulate_serial, &m);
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
