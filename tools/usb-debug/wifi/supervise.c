#define _DEFAULT_SOURCE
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

enum { WIFI_WAIT_SECONDS = 60, LISTEN_SECONDS = 300 };
enum { START_CONFIG = 64, START_WIFI_TIMEOUT = 69, START_LOCAL = 70 };
static const char wifi[] = "wlan0";
static volatile sig_atomic_t stopping;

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
            (i->ifa_flags & IFF_UP) && strcmp(i->ifa_name, wifi) == 0 &&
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

static int supervise(pid_t listener)
{
    int status;
    long start = now();
    while (!stopping && !expired(start, LISTEN_SECONDS)) {
        pid_t result = reap(listener, &status, WNOHANG);
        if (result != 0)
            return result == listener && WIFEXITED(status) ? WEXITSTATUS(status) : 1;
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
        pid_t result = reap(listener, &status, WNOHANG);
        if (result != 0)
            return result == listener && WIFEXITED(status) ? WEXITSTATUS(status) : 1;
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

    pid_t listener = fork();
    if (listener == 0) {
        execl("./dropbear", "./dropbear", "-F", "-E", "-s", "-j", "-k", "-m",
              "-I", "20", "-M", "300", "-T", "2", "-D", ".", "-r", "host-key",
              "-P", "listener.pid", "-l", wifi, "-p", endpoint, "-c", command,
              (char *)NULL);
        _exit(127);
    }
    int result = listener < 0 ? START_LOCAL : supervise(listener);
    unlink("active");
    return result;
}
