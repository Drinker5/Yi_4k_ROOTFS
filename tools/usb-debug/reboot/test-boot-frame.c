/* Check the byte contract independently of the peer producing each frame. */
#include "boot-link.h"
#undef NDEBUG
#include <assert.h>
#include <stdio.h>
#include <string.h>

#define NOW UINT64_C(0x8877665544332211)
#define ID_BYTES "\x11\x22\x33\x44\x55\x66\x77\x88"
static const uint8_t frames[][16] = {
    "YIB1HELO" ID_BYTES, "YIB1RDY!" ID_BYTES, "YIB1GRNT" ID_BYTES
};

static void reject(const void *data, size_t len)
{
    struct rtos_link r = { .choice = { .boot = NOW, .requested = true, .released = true },
                           .hello_sent = true };
    struct linux_link l = { .choice.boot = NOW };
    struct frame out;
    assert(rtos_rx(&r, NOW, data, len, &out) == NONE);
    assert(!r.choice.ready && r.choice.owner == UNDECIDED && r.choice.boot == NOW);
    assert(linux_rx(&l, NOW, data, len) == NONE && !l.hello);
    assert(l.choice.state == WAITING);
    l.hello = true;
    assert(linux_tick(&l, NOW, true, &out) == SEND_READY);
    assert(linux_rx(&l, NOW, data, len) == NONE && l.choice.state == PREPARED);
}

static void check_frames(void)
{
    struct rtos_link r = { .choice.boot = NOW };
    struct linux_link l = { .choice.boot = NOW };
    struct frame out;
    /* Deliberately offset the input, including the 64-bit generation. */
    _Alignas(8) uint8_t buf[17];
    uint8_t *p = buf + 1;
    assert(rtos_local(&r, NOW, NOW, REQUEST_RNDIS, &out) == NONE);
    assert(rtos_local(&r, NOW, NOW, RELEASED, &out) == NONE);
    assert(rtos_tick(&r, NOW, NULL) == NONE);
    assert(rtos_rx(&r, NOW, frames[1], 16, &out) == NONE && !r.choice.ready);
    assert(rtos_tick(&r, NOW, &out) == SEND_HELLO);
    assert(!memcmp(out.data, frames[0], 16));
    memcpy(p, frames[0], 16);
    assert(rtos_rx(&r, NOW, p, 16, &out) == NONE && !r.choice.ready);
    assert(linux_rx(&l, NOW, p, 16) == NONE);
    assert(linux_tick(&l, NOW, true, NULL) == NONE);
    assert(linux_rx(&l, NOW, frames[2], 16) == NONE && l.choice.state == WAITING);
    assert(linux_tick(&l, NOW, true, &out) == SEND_READY);
    assert(!memcmp(out.data, frames[1], 16));
    memcpy(p, frames[1], 16);
    assert(linux_rx(&l, NOW, p, 16) == NONE && l.choice.state == PREPARED);
    assert(rtos_rx(&r, NOW, p, 16, &out) == SEND_GRANT);
    assert(!memcmp(out.data, frames[2], 16));
    memcpy(p, frames[2], 16);
    assert(rtos_rx(&r, NOW, p, 16, &out) == NONE);
    struct linux_link failed = l;
    assert(linux_tick(&failed, NOW, false, NULL) == NONE);
    assert(linux_rx(&failed, NOW, p, 16) == NONE && failed.choice.state == STOPPED);
    assert(linux_rx(&l, NOW, p, 16) == START_LINUX_USB);
}

int main(void)
{
    check_frames();
    reject(NULL, 16);
    unsigned flips = 0;
    for (unsigned i = 0; i < sizeof frames / sizeof frames[0]; ++i) {
        uint8_t buf[17] = {0};
        memcpy(buf, frames[i], 16);
        for (size_t len = 0; len < 16; ++len)
            reject(buf, len);
        reject(buf, 17);
        for (unsigned bit = 0; bit < 128; ++bit) {
            buf[bit / 8] ^= 1u << (bit % 8);
            reject(buf, 16);
            buf[bit / 8] ^= 1u << (bit % 8);
            ++flips;
        }
    }
    printf("PASS: frame vectors, lengths, directions, %u single-bit changes\n", flips);
    return 0;
}
