/* Zig may pass -DNDEBUG for optimized builds; assertions are this test. */
#undef NDEBUG
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "bulk-uvc.h"
#include "pattern.h"

static void check_controls(void)
{
    struct yi_uvc_setup get = {0xa1, 0x87, YI_PROBE << 8, 4, YI_PROBE_BYTES};
    struct yi_uvc_setup set = {0x21, 1, YI_PROBE << 8, 4, YI_PROBE_BYTES};
    unsigned char reply[YI_PROBE_BYTES], value[YI_PROBE_BYTES], selector;
    unsigned int request;

    assert(yi_uvc_stream_setup(&get, 4, value, &selector) == YI_PROBE_BYTES);
    assert(selector == 0);
    get.value = YI_COMMIT << 8;
    for (request = 0x81; request <= 0x83; ++request) {
        get.request = request;
        assert(yi_uvc_stream_setup(&get, 4, reply, &selector) == YI_PROBE_BYTES);
        assert(memcmp(reply, value, sizeof(value)) == 0);
    }
    get.request = 0x85;
    assert(yi_uvc_stream_setup(&get, 4, reply, &selector) == 2);
    assert(reply[0] == YI_PROBE_BYTES && reply[1] == 0);
    get.request = 0x86;
    assert(yi_uvc_stream_setup(&get, 4, reply, &selector) == 1 && reply[0] == 3);
    get.request = 0x81;
    get.length = 8;
    assert(yi_uvc_stream_setup(&get, 4, reply, &selector) == 8);
    get.value = 99 << 8;
    assert(yi_uvc_stream_setup(&get, 4, reply, &selector) == -1);
    get.value = (YI_COMMIT << 8) | 1;
    assert(yi_uvc_stream_setup(&get, 4, reply, &selector) == -1);
    assert(yi_uvc_stream_setup(&set, 4, reply, &selector) == YI_PROBE_BYTES);
    assert(selector == YI_PROBE);
    set.value = YI_COMMIT << 8;
    assert(yi_uvc_stream_setup(&set, 4, reply, &selector) == YI_PROBE_BYTES);
    assert(selector == YI_COMMIT);
    assert(yi_uvc_stream_setup(&set, 3, reply, &selector) == -1 && selector == 0);
    set.length = YI_PROBE_BYTES + 1;
    assert(yi_uvc_stream_setup(&set, 4, reply, &selector) == -1 && selector == 0);
    set.length = YI_PROBE_BYTES;
    set.type = 0xc1; /* vendor, not class */
    assert(yi_uvc_stream_setup(&set, 4, reply, &selector) == -1);
    assert(yi_uvc_accept(YI_PROBE, value, sizeof(value)));
    assert(yi_uvc_accept(YI_COMMIT, value, sizeof(value)));
    assert(!yi_uvc_accept(YI_COMMIT, value, sizeof(value) - 1));
    assert(!yi_uvc_accept(YI_COMMIT, value, sizeof(value) + 1));
    value[2] = 2;
    assert(!yi_uvc_accept(YI_PROBE, value, sizeof(value)));
    value[2] = 1;
    value[4] ^= 1;
    assert(yi_uvc_accept(YI_PROBE, value, sizeof(value)));
    assert(!yi_uvc_accept(YI_COMMIT, value, sizeof(value)));
    memset(value, 0, sizeof(value));
    assert(yi_uvc_accept(YI_PROBE, value, sizeof(value)));
    value[22] = 1;
    assert(!yi_uvc_accept(YI_PROBE, value, sizeof(value)));
}

static int write_payloads(FILE *out)
{
    static unsigned char frame[FRAME_BYTES];
    unsigned char transfer[YI_PAYLOAD];
    unsigned int number, offset, length;

    for (number = 0; number < 3; ++number) {
        render_frame(frame, number);
        for (offset = 0; offset < FRAME_BYTES; offset += length - YI_HEADER) {
            unsigned char prefix[2];
            length = yi_uvc_payload(transfer, frame, offset, number);
            assert(length > YI_HEADER && length <= YI_PAYLOAD);
            prefix[0] = length & 0xff;
            prefix[1] = length >> 8;
            if (fwrite(prefix, 1, sizeof(prefix), out) != sizeof(prefix) ||
                fwrite(transfer, 1, length, out) != length)
                return 0;
        }
        assert(offset == FRAME_BYTES);
        assert(yi_uvc_payload(transfer, frame, offset, number) == 0);
    }
    return 1;
}

int main(int argc, char **argv)
{
    const struct yi_uvc_setup probe = {0xa1, 0x81, YI_PROBE << 8, 4, YI_PROBE_BYTES};
    unsigned char descriptors[YI_DESCRIPTOR_BYTES], control[YI_PROBE_BYTES];
    unsigned char selector;
    FILE *out;
    int ok;

    if (argc != 2) {
        fprintf(stderr, "Usage: %s CAPTURE.bin\n", argv[0]);
        return EXIT_FAILURE;
    }
    check_controls();
    out = fopen(argv[1], "wb");
    if (!out) {
        perror(argv[1]);
        return EXIT_FAILURE;
    }
    yi_uvc_descriptors(descriptors, 3, 4, 0x85, 64);
    ok = fwrite(descriptors, 1, sizeof(descriptors), out) == sizeof(descriptors);
    yi_uvc_descriptors(descriptors, 3, 4, 0x85, 512);
    ok = ok && fwrite(descriptors, 1, sizeof(descriptors), out) == sizeof(descriptors);
    assert(yi_uvc_stream_setup(&probe, 4, control, &selector) == sizeof(control));
    ok = ok && fwrite(control, 1, sizeof(control), out) == sizeof(control);
    ok = ok && write_payloads(out);
    if (fclose(out) != 0 || !ok) {
        perror(argv[1]);
        return EXIT_FAILURE;
    }
    return EXIT_SUCCESS;
}
