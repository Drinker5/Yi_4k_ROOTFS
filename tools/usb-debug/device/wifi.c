#define _GNU_SOURCE
#include "status.h"
#include "transport.h"

#include <errno.h>
#include <fcntl.h>
#include <linux/magic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <sys/sysinfo.h>
#include <sys/vfs.h>
#include <unistd.h>

static volatile sig_atomic_t interrupted;
#ifdef YID_LIVE
int request_live(int runtime, bool start);
#endif
static const char active_name[] = "active";
static const char stop_name[] = "stop";

struct wifi_session {
    int runtime;
    struct stat active;
    struct debug_status status;
};

static int fail(const char *reason)
{
    fprintf(stderr, "yi-wifi-session: %s\n", reason);
    return 1;
}

static void on_signal(int signo)
{
    (void)signo;
    interrupted = 1;
}

static bool setup_signals(void)
{
    struct sigaction action = {.sa_handler = on_signal};
    sigemptyset(&action.sa_mask);
    if (sigaction(SIGTERM, &action, NULL) < 0 ||
        sigaction(SIGINT, &action, NULL) < 0 ||
        sigaction(SIGHUP, &action, NULL) < 0)
        return false;
    action.sa_handler = SIG_IGN;
    return sigaction(SIGPIPE, &action, NULL) == 0;
}

static bool nonblocking(int fd, int wrong_mode)
{
    int flags = fcntl(fd, F_GETFL);
    return flags >= 0 && (flags & O_ACCMODE) != wrong_mode &&
           fcntl(fd, F_SETFL, flags | O_NONBLOCK) == 0;
}

static int open_runtime(const char *path)
{
    static const char prefix[] = "/tmp/yi-wifi-debug.";
    if (strncmp(path, prefix, sizeof prefix - 1) ||
        !path[sizeof prefix - 1] || strchr(path + sizeof prefix - 1, '/'))
        return -1;

    const int flags = O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC;
    int tmp = open("/tmp", flags);
    if (tmp < 0)
        return -1;
    int runtime = openat(tmp, path + sizeof "/tmp/" - 1, flags);
    close(tmp);
    if (runtime < 0)
        return -1;

    struct stat s;
    struct statfs fs;
    if (fstat(runtime, &s) < 0 || (s.st_mode & 07777) != 0700 ||
        s.st_uid != geteuid() || fstatfs(runtime, &fs) < 0 || fs.f_type != TMPFS_MAGIC) {
        close(runtime);
        return -1;
    }
    return runtime;
}

static bool active_marker(const struct stat *s)
{
    return S_ISREG(s->st_mode) && s->st_size == 0;
}

static bool session_active(void *ctx)
{
    const struct wifi_session *session = ctx;
    struct stat s;
    return fstatat(session->runtime, stop_name, &s, AT_SYMLINK_NOFOLLOW) < 0 &&
           errno == ENOENT &&
           fstatat(session->runtime, active_name, &s, AT_SYMLINK_NOFOLLOW) == 0 &&
           active_marker(&s) &&
           s.st_dev == session->active.st_dev && s.st_ino == session->active.st_ino;
}

static void wifi_status(void *ctx, bool kernel, char *out, size_t cap)
{
    struct wifi_session *session = ctx;
    debug_status_fields(&session->status, kernel, out, cap);
    if (!kernel)
        return;

    /* Aggregate counters only: never copy command lines or log contents. */
    struct sysinfo info;
    struct stat log;
    char extra[96] = "";
    if (sysinfo(&info) == 0)
        snprintf(extra, sizeof extra, ";tasks=%u;uptime_s=%ld",
                 (unsigned)info.procs, (long)info.uptime);
    if (lstat("/var/log/messages", &log) == 0 && S_ISREG(log.st_mode)) {
        size_t used = strlen(extra);
        snprintf(extra + used, sizeof extra - used, ";messages_bytes=%lld",
                 (long long)log.st_size);
    }
    if (strlen(out) + strlen(extra) < cap)
        strcat(out, extra);
}

static int serve_session(struct wifi_session *session)
{
    if (!session_active(session))
        return fail("inactive-runtime");
    session->status.root = open("/", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    if (session->status.root < 0)
        return fail("telemetry-root-unavailable");
    enum debug_link_result link = debug_serve(STDIN_FILENO, STDOUT_FILENO, wifi_status,
                                             session_active, session, &interrupted);
    close(session->status.root);
    if (link != DEBUG_LINK_STOP)
        return 0;

    /* Commit only after the whole ACK was written, while still holding flock. */
    int stop = openat(session->runtime, stop_name,
                      O_WRONLY | O_CLOEXEC | O_NOFOLLOW | O_CREAT | O_EXCL, 0600);
    if (stop < 0 || close(stop) < 0)
        return fail("stop-create-failed");
    return 0;
}

static int run_session(int runtime)
{
    if (flock(runtime, LOCK_EX | LOCK_NB) < 0)
        return fail(errno == EWOULDBLOCK ? "already-running" : "runtime-lock-failed");

    struct stat s;
    if (fstatat(runtime, stop_name, &s, AT_SYMLINK_NOFOLLOW) == 0)
        return fail("stopped");
    if (errno != ENOENT)
        return fail("stop-check-failed");

    /* Hold the inode so that removing and replacing active revokes this session. */
    int active = openat(runtime, active_name, O_PATH | O_NOFOLLOW | O_CLOEXEC);
    if (active < 0)
        return fail("inactive-runtime");
    struct wifi_session session = {.runtime = runtime};
    int rc;
    if (fstat(active, &session.active) != 0 || !active_marker(&session.active))
        rc = fail("inactive-runtime");
#ifdef YID_LIVE
    else if (strcmp(getenv("SSH_ORIGINAL_COMMAND"), "yid1"))
        rc = session_active(&session) && !interrupted
            ? request_live(runtime, !strcmp(getenv("SSH_ORIGINAL_COMMAND"), "live-start"))
            : fail("inactive-runtime");
#endif
    else
        rc = serve_session(&session);
    close(active);
    return rc;
}

int main(int argc, char **argv)
{
    const char *cmd = getenv("SSH_ORIGINAL_COMMAND");
    if (!cmd || (strcmp(cmd, "yid1")
#ifdef YID_LIVE
                 && strcmp(cmd, "live-start") && strcmp(cmd, "live-stop")
#endif
                 ))
        return fail("expected-original-command-yid1");
    if (getenv("SSH_TTY") || isatty(STDIN_FILENO) || isatty(STDOUT_FILENO))
        return fail("pty-not-allowed");
    if (argc != 2)
        return fail("expected-runtime-path");
    if (!setup_signals() || !nonblocking(STDIN_FILENO, O_WRONLY) ||
        !nonblocking(STDOUT_FILENO, O_RDONLY))
        return fail("stdio-setup-failed");

    int runtime = open_runtime(argv[1]);
    if (runtime < 0)
        return fail("invalid-runtime");
    int rc = run_session(runtime);
    close(runtime);
    return rc;
}
