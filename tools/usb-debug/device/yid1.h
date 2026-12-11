#ifndef YID1_H
#define YID1_H

#include <stdbool.h>
#include <stddef.h>

enum { YID1_REQUEST_MAX = 128, YID1_RESPONSE_MAX = 4096 };

struct yid1_reader {
    char line[YID1_REQUEST_MAX];
    size_t used;
    bool discard;
};

enum yid1_command { YID1_PING, YID1_STATUS, YID1_USB, YID1_STOP, YID1_UNKNOWN };

struct yid1_request {
    char id[33];
    enum yid1_command command;
};

/* A zero-initialized reader starts at a connection boundary. */
bool yid1_feed(struct yid1_reader *, unsigned char, struct yid1_request *);
/* Returns byte count (including CAN LF prefix and LF), or zero if it won't fit. */
size_t yid1_reply(char *, size_t, const struct yid1_request *, const char *telemetry);

#endif
