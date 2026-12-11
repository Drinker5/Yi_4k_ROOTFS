#define _GNU_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <ifaddrs.h>
#include <linux/magic.h>
#include <net/if.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/statfs.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

enum { WIFI_WAIT_SECONDS = 180, LISTEN_SECONDS = 300 };
enum { START_CONFIG = 64, START_WIFI_TIMEOUT = 69, START_LOCAL = 70 };
enum {
    START_HOST_KEY = 71, START_INTERFACE = 72, START_LISTEN = 73,
    START_CRYPTO = 74, START_CRASH = 75
};
#ifdef YID_RNDIS
static const char link_name[] = "usb0";
#else
static const char link_name[] = "wlan0";
#endif
static volatile sig_atomic_t stopping;

struct startup_log {
    int fd;
    size_t used;
    bool started;
    char text[1024];
};

static void on_signal(int signo)
{
    (void)signo;
    stopping = 1;
}

static bool private_address(const char *text, struct in_addr *address)
{
    if (inet_pton(AF_INET, text, address) != 1)
        return false;
    uint32_t ip = ntohl(address->s_addr);
    return (ip >> 24) == 10 || (ip >> 20) == 0xac1 || (ip >> 16) == 0xc0a8;
}

static bool wifi_has_address(struct in_addr address)
{
    struct ifaddrs *interfaces;
    if (getifaddrs(&interfaces) != 0)
        return false;
    bool found = false;
    for (struct ifaddrs *i = interfaces; i; i = i->ifa_next) {
        if (i->ifa_addr && i->ifa_addr->sa_family == AF_INET &&
            (i->ifa_flags & IFF_UP) && strcmp(i->ifa_name, link_name) == 0 &&
            ((struct sockaddr_in *)i->ifa_addr)->sin_addr.s_addr == address.s_addr) {
            found = true;
            break;
        }
    }
    freeifaddrs(interfaces);
    return found;
}

static long now(void)
{
    struct timespec time;
    return clock_gettime(CLOCK_MONOTONIC, &time) == 0 ? time.tv_sec : -1;
}

static void pause_short(void)
{
    const struct timespec delay = {0, 100000000};
    nanosleep(&delay, NULL);
}

static bool expired(long start, long seconds)
{
    long current = now();
    return start < 0 || current < 0 || current - start >= seconds;
}

static pid_t reap(pid_t pid, int *status, int flags)
{
    pid_t result;
    do {
        result = waitpid(pid, status, flags);
    } while (result < 0 && errno == EINTR);
    return result;
}

static void drain_log(struct startup_log *log)
{
    char chunk[1024];
    ssize_t count = read(log->fd, chunk, sizeof chunk);
    if (count <= 0 || log->started)
        return;
    size_t remaining = sizeof log->text - 1 - log->used;
    size_t copy = (size_t)count < remaining ? (size_t)count : remaining;
    memcpy(log->text + log->used, chunk, copy);
    log->used += copy;
    log->text[log->used] = '\0';
    log->started = strstr(log->text, " Not backgrounding\n") != NULL;
}

static int listener_result(pid_t listener, pid_t reaped, int status,
                           struct startup_log *log)
{
    drain_log(log);
    if (reaped != listener)
        return 1;
    if (WIFSIGNALED(status))
        return 128 + WTERMSIG(status);
    if (!WIFEXITED(status))
        return 1;
    int code = WEXITSTATUS(status);
    if (code != 1 || log->started)
        return code;
    if (strstr(log->text, "No hostkeys available.") ||
        strstr(log->text, "Early exit: String too long"))
        return START_HOST_KEY;
    if (strstr(log->text, "Couldn't set SO_BINDTODEVICE") ||
        strstr(log->text, "Couldn't attach interface filter"))
        return START_INTERFACE;
    if (strstr(log->text, "No listening ports available."))
        return START_LISTEN;
    if (strstr(log->text, "Error registering crypto"))
        return START_CRYPTO;
    if (strstr(log->text, "Aiee, segfault!"))
        return START_CRASH;
    return code;
}

static int supervise(pid_t listener, struct startup_log *log)
{
    int status = 0;
    long start = now();
    while (!stopping && !expired(start, LISTEN_SECONDS)) {
        drain_log(log);
        pid_t result = reap(listener, &status, WNOHANG);
        if (result != 0)
            return listener_result(listener, result, status, log);
        struct stat marker;
        if (lstat("stop", &marker) == 0 || errno != ENOENT)
            break;
        pause_short();
    }

    unlink("active");
    // The listener is our unreaped child; its PID cannot have been reused.
    kill(listener, SIGTERM);
    start = now();
    do {
        drain_log(log);
        pid_t result = reap(listener, &status, WNOHANG);
        if (result != 0)
            return listener_result(listener, result, status, log);
        pause_short();
    } while (!expired(start, 2));
    kill(listener, SIGKILL);
    reap(listener, &status, 0);
    return 1;
}

int main(int argc, char **argv)
{
    struct in_addr address;
    if (argc != 3 || !private_address(argv[2], &address))
        return START_CONFIG;
#ifdef YID_RNDIS
    if (strcmp(argv[2], "192.168.100.1") != 0)
        return START_CONFIG;
#endif
    const char prefix[] = "/tmp/yi-wifi-debug.";
    const char *runtime = argv[1];
    if (strncmp(runtime, prefix, sizeof prefix - 1) != 0)
        return START_CONFIG;
    const char *suffix = runtime + sizeof prefix - 1;
    if (strlen(suffix) != 8 || strspn(suffix,
            "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789") != 8)
        return START_CONFIG;
    struct stat mode;
    struct statfs fs;
    if (geteuid() != 0 || lstat(runtime, &mode) != 0 || !S_ISDIR(mode.st_mode) ||
        mode.st_uid != 0 || (mode.st_mode & 0777) != 0700 || chdir(runtime) != 0 ||
        statfs(".", &fs) != 0 || fs.f_type != TMPFS_MAGIC)
        return START_CONFIG;

    struct sigaction action = {.sa_handler = on_signal};
    sigemptyset(&action.sa_mask);
    if (sigaction(SIGTERM, &action, NULL) != 0 || sigaction(SIGHUP, &action, NULL) != 0 ||
        sigaction(SIGINT, &action, NULL) != 0)
        return START_LOCAL;
    char endpoint[22], command[96];
    snprintf(endpoint, sizeof endpoint, "%s:22222", argv[2]);
    snprintf(command, sizeof command, "%s/yi-wifi-session %s", runtime, runtime);

    long start = now();
    while (!stopping && !wifi_has_address(address)) {
        if (expired(start, WIFI_WAIT_SECONDS))
            return START_WIFI_TIMEOUT;
        pause_short();
    }
    if (stopping)
        return START_LOCAL;
    int active = open("active", O_CREAT | O_EXCL | O_WRONLY | O_CLOEXEC, 0600);
    if (active < 0)
        return START_LOCAL;
    close(active);

    // Keep only a fixed-size startup prefix in RAM. The listener never blocks on logging.
    int stderr_pipe[2];
    if (pipe2(stderr_pipe, O_CLOEXEC | O_NONBLOCK) != 0) {
        unlink("active");
        return START_LOCAL;
    }
    pid_t listener = fork();
    if (listener == 0) {
        close(stderr_pipe[0]);
        if (stderr_pipe[1] == STDERR_FILENO) {
            if (fcntl(STDERR_FILENO, F_SETFD, 0) < 0)
                _exit(START_LOCAL);
        } else if (dup2(stderr_pipe[1], STDERR_FILENO) < 0) {
            _exit(START_LOCAL);
        }
        execl("./dropbear", "./dropbear", "-F", "-E", "-s", "-j", "-k", "-m",
              "-I", "20", "-M", "300", "-T", "2", "-D", ".", "-r", "host-key",
              "-P", "listener.pid", "-l", link_name, "-p", endpoint, "-c", command,
              (char *)NULL);
        _exit(127);
    }
    close(stderr_pipe[1]);
    struct startup_log log = {.fd = stderr_pipe[0]};
    int result = listener < 0 ? START_LOCAL : supervise(listener, &log);
    close(stderr_pipe[0]);
    unlink("active");
    return result;
}
