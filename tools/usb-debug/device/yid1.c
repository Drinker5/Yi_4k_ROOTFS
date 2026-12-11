#include "yid1.h"

#include <stdio.h>
#include <string.h>

static bool request(const char *line, size_t size, struct yid1_request *out)
{
    const char prefix[] = "YID1 REQ ";
    const size_t id_start = sizeof prefix - 1, cmd_start = id_start + 33;

    if (size && line[size - 1] == '\r')
        --size;
    if (size <= cmd_start || size > cmd_start + 32 ||
        memcmp(line, prefix, id_start) || line[cmd_start - 1] != ' ')
        return false;
    for (size_t i = id_start; i < id_start + 32; ++i)
        if (!((line[i] >= '0' && line[i] <= '9') ||
              (line[i] >= 'a' && line[i] <= 'f')))
            return false;
    for (size_t i = cmd_start; i < size; ++i)
        if (line[i] < 'a' || line[i] > 'z')
            return false;

    memcpy(out->id, line + id_start, 32);
    out->id[32] = 0;
    const char *cmd = line + cmd_start;
    size_t length = size - cmd_start;
    if (length == 4 && !memcmp(cmd, "ping", length))
        out->command = YID1_PING;
    else if (length == 6 && !memcmp(cmd, "status", length))
        out->command = YID1_STATUS;
    else if (length == 3 && !memcmp(cmd, "usb", length))
        out->command = YID1_USB;
    else if (length == 4 && !memcmp(cmd, "stop", length))
        out->command = YID1_STOP;
    else
        out->command = YID1_UNKNOWN;
    return true;
}

bool yid1_feed(struct yid1_reader *r, unsigned char byte, struct yid1_request *out)
{
    if (byte == '\n') {
        bool valid = !r->discard && request(r->line, r->used, out);
        r->used = 0;
        r->discard = false;
        return valid;
    }
    if (r->discard || r->used == sizeof r->line ||
        (byte != '\r' && (byte < 0x20 || byte > 0x7e)))
        r->discard = true;
    else
        r->line[r->used++] = (char)byte;
    return false;
}

size_t yid1_reply(char *dst, size_t capacity, const struct yid1_request *req,
                  const char *telemetry)
{
    const char *status = "OK", *value = telemetry;
    switch (req->command) {
    case YID1_PING: value = "pong"; break;
    case YID1_STOP: value = "stopping"; break;
    case YID1_UNKNOWN: status = "ERR"; value = "unknown-command"; break;
    default: break;
    }
    int n = snprintf(dst, capacity, "\x18\nYID1 %s %s %s\n", status, req->id, value);
    return n >= 3 && (size_t)n < capacity && n <= YID1_RESPONSE_MAX + 3 ? (size_t)n : 0;
}
