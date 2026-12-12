/* Experimental one-cycle USB Live requests. Only linked by build.sh --live. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/magic.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/vfs.h>
#include <sys/wait.h>
#include <unistd.h>

static const char config[] =
    "<mode>sta</mode>\n<ssid>None+usb</ssid>\n<psk>00000000</psk>\n"
    "<resolution>1080p</resolution>\n<rate>3</rate>\n"
    "<rtmpurl>rtmp://192.168.100.7:1935/live/camera</rtmpurl>\n";
static const char path[] = "/tmp/rtmp_info.conf";
static const char marker[] = "/tmp/network.active";
static const char owner[] = "live.conf";

static bool usb_peer(void)
{
    const char *peer = getenv("SSH_CONNECTION");
    const char prefix[] = "192.168.100.7 ";
    if (!peer || strncmp(peer, prefix, sizeof prefix - 1))
        return false;
    peer += sizeof prefix - 1;
    size_t digits = strspn(peer, "0123456789");
    return digits && digits <= 5 && !strcmp(peer + digits, " 192.168.100.1 22222");
}

static bool prepare(int runtime)
{
    struct stat s;
    if (lstat(marker, &s) == 0 || errno != ENOENT)
        return false;
    /* Publish a complete file exclusively, preserving any other Live session. */
    int fd = openat(runtime, owner, O_CREAT | O_EXCL | O_WRONLY | O_CLOEXEC, 0600);
    if (fd < 0)
        return false;
    ssize_t n = write(fd, config, sizeof config - 1);
    if (close(fd) || n != (ssize_t)sizeof config - 1 ||
        linkat(runtime, owner, AT_FDCWD, path, 0)) {
        unlinkat(runtime, owner, 0);
        return false;
    }
    return true;
}

static bool own_live(int runtime)
{
    struct stat a, b, m;
    if (fstatat(runtime, owner, &a, AT_SYMLINK_NOFOLLOW) || lstat(path, &b) ||
        !S_ISREG(a.st_mode) || a.st_dev != b.st_dev || a.st_ino != b.st_ino ||
        lstat(marker, &m) || !S_ISREG(m.st_mode) || m.st_size)
        return false;
    int fd = open(path, O_RDONLY | O_NOFOLLOW | O_CLOEXEC);
    if (fd < 0)
        return false;
    char buf[sizeof config];
    ssize_t n = read(fd, buf, sizeof buf);
    close(fd);
    if (n != (ssize_t)sizeof config - 1 || memcmp(buf, config, sizeof config - 1))
        return false;
    /* Do not resend an event after an ambiguous acknowledgement. */
    int once = openat(runtime, "live.stop", O_CREAT | O_EXCL | O_WRONLY | O_CLOEXEC, 0600);
    return once >= 0 && !close(once);
}

int request_live(int runtime, bool start)
{
    struct statfs fs;
    if (!usb_peer() || statfs("/tmp", &fs) || fs.f_type != TMPFS_MAGIC ||
        access("/usr/bin/SendToRTOS", X_OK))
        return 2;
    if (!(start ? prepare(runtime) : own_live(runtime)))
        return 3;
    /* v1.10.52 returns the RTMP payload byte count, not a shell success code.
     * Only a normally exited notifier can acknowledge delivery. The host still
     * has to verify the actual stream and API state. */
    pid_t notifier = fork();
    if (notifier < 0)
        return 5;
    if (notifier == 0) {
        alarm(4);
        execl("/usr/bin/SendToRTOS", "SendToRTOS", "rtmp", start ? "1" : "7", (char *)NULL);
        _exit(127);
    }
    int status;
    while (waitpid(notifier, &status, 0) < 0) {
        if (errno != EINTR)
            return 5;
    }
    if (!WIFEXITED(status))
        return 5;
    int result = WEXITSTATUS(status);
    if (result == 4)
        return 0;
    return result ? result : 5;
}
