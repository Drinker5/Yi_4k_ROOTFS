#define _DEFAULT_SOURCE
#include "transport.h"
#include "yid1.h"

#include <errno.h>
#include <poll.h>
#include <stdint.h>
#include <termios.h>
#include <time.h>
#include <unistd.h>

int debug_configure_tty(int fd)
{
    struct termios t;
    if (tcgetattr(fd, &t) < 0)
        return -1;
    cfmakeraw(&t);
    t.c_cflag &= ~(CRTSCTS | CSTOPB);
    t.c_cflag |= CLOCAL | CREAD;
    t.c_iflag &= ~(IXON | IXOFF | IXANY);
    t.c_cc[VMIN] = 1;
    t.c_cc[VTIME] = 0;
    if (cfsetispeed(&t, B115200) < 0 || cfsetospeed(&t, B115200) < 0)
        return -1;
    return tcsetattr(fd, TCSAFLUSH, &t);
}

static int64_t monotonic_ms(void)
{
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t) < 0)
        return -1;
    return (int64_t)t.tv_sec * 1000 + t.tv_nsec / 1000000;
}

static bool send_reply(int fd, const char *buf, size_t count,
                       const volatile sig_atomic_t *interrupted)
{
    int64_t deadline = monotonic_ms();
    if (deadline < 0)
        return false;
    deadline += 500;
    while (count && !*interrupted) {
        int64_t now = monotonic_ms();
        if (now < 0 || now >= deadline)
            break;
        ssize_t wrote = write(fd, buf, count);
        if (wrote > 0) {
            buf += wrote;
            count -= (size_t)wrote;
        } else if (wrote < 0 && errno == EAGAIN) {
            struct pollfd p = {fd, POLLOUT, 0};
            int rc = poll(&p, 1, (int)(deadline - now));
            if ((rc < 0 && errno != EINTR) ||
                (rc > 0 && (p.revents & (POLLERR | POLLHUP | POLLNVAL))))
                break;
        } else if (wrote >= 0 || errno != EINTR) {
            break;
        }
    }
    return count == 0;
}

enum debug_link_result debug_serve(int in, int out, debug_telemetry telemetry,
                                  debug_continue keep_running, void *ctx,
                                  const volatile sig_atomic_t *interrupted)
{
    struct yid1_reader reader = {0};
    while (!*interrupted) {
        if (keep_running && !keep_running(ctx))
            return DEBUG_LINK_INTERRUPTED;
        const short bad = POLLERR | POLLHUP | POLLNVAL;
        const bool tty = in == out;
        struct pollfd p[] = {{in, POLLIN, 0}, {out, 0, 0}};
        /* Bound the signal-check race before poll, without a second wakeup fd. */
        int rc = poll(p, tty ? 1 : 2, 200);
        if (rc < 0 && errno != EINTR)
            break;
        if (rc <= 0)
            continue;
        if ((p[0].revents & (tty ? bad : (POLLERR | POLLNVAL))) ||
            (p[1].revents & bad))
            break;
        /* A pipe can report EOF with unread bytes, e.g. SSH input half-close. */
        if (!(p[0].revents & POLLIN)) {
            if (p[0].revents & POLLHUP)
                break;
            continue;
        }
        unsigned char buf[256];
        ssize_t read_size = read(in, buf, sizeof buf);
        if (read_size < 0 && (errno == EINTR || errno == EAGAIN))
            continue;
        if (read_size <= 0)
            break;
        for (ssize_t i = 0; i < read_size && !*interrupted; ++i) {
            struct yid1_request req;
            if (!yid1_feed(&reader, buf[i], &req))
                continue;
            if (keep_running && !keep_running(ctx))
                return DEBUG_LINK_INTERRUPTED;
            char payload[1024] = {0}, wire[YID1_RESPONSE_MAX + 4];
            if (req.command == YID1_STATUS || req.command == YID1_USB)
                telemetry(ctx, req.command == YID1_STATUS, payload, sizeof payload);
            size_t n = yid1_reply(wire, sizeof wire, &req, payload);
            if (keep_running && !keep_running(ctx))
                return DEBUG_LINK_INTERRUPTED;
            if (!n || !send_reply(out, wire, n, interrupted))
                return *interrupted ? DEBUG_LINK_INTERRUPTED : DEBUG_LINK_LOST;
            if (req.command == YID1_STOP)
                return DEBUG_LINK_STOP;
        }
    }
    return *interrupted ? DEBUG_LINK_INTERRUPTED : DEBUG_LINK_LOST;
}
