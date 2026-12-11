#include "bulk-uvc.h"
#include "pattern.h"

#define BYTE(value, shift) (((value) >> (shift)) & 0xff)
#define LE16(value) BYTE(value, 0), BYTE(value, 8)
#define LE32(value) LE16(value), BYTE(value, 16), BYTE(value, 24)

enum {
    IAD = 0x0b, INTERFACE = 0x04, CLASS_INTERFACE = 0x24, ENDPOINT = 0x05,
    VIDEO = 0x0e, CONTROL = 0x01, STREAMING = 0x02, VIDEO_COLLECTION = 0x03,
    VC_TOTAL = 13 + 18 + 9, VS_TOTAL = 14 + 27 + 30 + 6,
    BIT_RATE = FRAME_BYTES * YI_FPS * 8
};

void yi_uvc_descriptors(unsigned char *out, unsigned char control,
                        unsigned char stream, unsigned char endpoint,
                        unsigned int max_packet)
{
    const unsigned char descriptors[] = {
        8, IAD, control, 2, VIDEO, VIDEO_COLLECTION, 0, 0,
        9, INTERFACE, control, 0, 0, VIDEO, CONTROL, 0, 0,
        13, CLASS_INTERFACE, 1, LE16(0x0100), LE16(VC_TOTAL),
        LE32(48000000), 1, stream,
        /* Camera input terminal (ID 1); no advertised camera controls. */
        18, CLASS_INTERFACE, 2, 1, LE16(0x0201), 0, 0,
        LE16(0), LE16(0), LE16(0), 3, 0, 0, 0,
        9, CLASS_INTERFACE, 3, 2, LE16(0x0101), 0, 1, 0,
        /* Bulk streaming uses the endpoint in alternate setting zero. */
        9, INTERFACE, stream, 0, 1, VIDEO, STREAMING, 0, 0,
        14, CLASS_INTERFACE, 1, 1, LE16(VS_TOTAL), endpoint, 0, 2, 0, 0, 0, 1, 0,
        27, CLASS_INTERFACE, 4, 1, 1,
        'Y', 'U', 'Y', '2', 0x00, 0x00, 0x10, 0x00,
        0x80, 0x00, 0x00, 0xaa, 0x00, 0x38, 0x9b, 0x71,
        16, 1, 0, 0, 0, 0,
        30, CLASS_INTERFACE, 5, 1, 0, LE16(WIDTH), LE16(HEIGHT),
        LE32(BIT_RATE), LE32(BIT_RATE), LE32(FRAME_BYTES), LE32(YI_INTERVAL),
        1, LE32(YI_INTERVAL),
        6, CLASS_INTERFACE, 0x0d, 1, 1, 4,
        7, ENDPOINT, endpoint, 2, LE16(max_packet), 0
    };
    enum { check_descriptor_size = 1 / (sizeof(descriptors) == YI_DESCRIPTOR_BYTES) };
    unsigned int i;

    for (i = 0; i < sizeof(descriptors); ++i)
        out[i] = descriptors[i];
}

static int get_stream_control(unsigned int request, unsigned char *out)
{
    static const unsigned char mode[YI_PROBE_BYTES] = {
        LE16(1), 1, 1, LE32(YI_INTERVAL), LE16(0), LE16(0), LE16(0),
        LE16(0), LE16(0), LE32(FRAME_BYTES), LE32(YI_PAYLOAD)
    };
    unsigned int i;

    switch (request) {
    case 0x81: /* GET_CUR */
    case 0x82: /* GET_MIN */
    case 0x83: /* GET_MAX */
    case 0x87: /* GET_DEF */
        for (i = 0; i < sizeof(mode); ++i)
            out[i] = mode[i];
        return sizeof(mode);
    case 0x84: /* GET_RES: there is no second discrete value */
        for (i = 0; i < sizeof(mode); ++i)
            out[i] = 0;
        return sizeof(mode);
    case 0x85: /* GET_LEN */
        out[0] = sizeof(mode);
        out[1] = 0;
        return 2;
    case 0x86: /* GET_INFO: GET and SET are supported */
        out[0] = 3;
        return 1;
    default:
        return -1;
    }
}

int yi_uvc_stream_setup(const struct yi_uvc_setup *setup,
                        unsigned int stream_interface, unsigned char *out,
                        unsigned char *set_selector)
{
    unsigned int selector = setup->value >> 8;
    int reply;

    *set_selector = 0;
    if (setup->index != stream_interface || (setup->value & 0xff) ||
        (selector != YI_PROBE && selector != YI_COMMIT))
        return -1;
    if (setup->type == 0x21) { /* CLASS | INTERFACE | OUT */
        if (setup->request != 1 || setup->length != YI_PROBE_BYTES)
            return -1;
        *set_selector = selector;
        return YI_PROBE_BYTES;
    }
    if (setup->type != 0xa1 || !setup->length) /* CLASS | INTERFACE | IN */
        return -1;
    reply = get_stream_control(setup->request, out);
    if (reply > 0 && (unsigned int)reply > setup->length)
        return setup->length;
    return reply;
}

static unsigned long get_le32(const unsigned char *data)
{
    return (unsigned long)data[0] | (unsigned long)data[1] << 8 |
           (unsigned long)data[2] << 16 | (unsigned long)data[3] << 24;
}

int yi_uvc_accept(unsigned int selector, const unsigned char *data,
                  unsigned int length)
{
    unsigned long interval, frame_size, payload_size;

    if ((selector != YI_PROBE && selector != YI_COMMIT) || length != YI_PROBE_BYTES)
        return 0;
    interval = get_le32(data + 4);
    frame_size = get_le32(data + 18);
    payload_size = get_le32(data + 22);
    if (selector == YI_PROBE)
        return data[2] <= 1 && data[3] <= 1 &&
               (payload_size == 0 || payload_size >= YI_PAYLOAD);

    return data[2] == 1 && data[3] == 1 && interval == YI_INTERVAL &&
           frame_size == FRAME_BYTES && payload_size == YI_PAYLOAD;
}

unsigned int yi_uvc_payload(unsigned char *out, const unsigned char *frame,
                            unsigned int offset, unsigned int fid)
{
    unsigned int i, length;

    if (offset >= FRAME_BYTES)
        return 0;
    length = FRAME_BYTES - offset;
    if (length > YI_PAYLOAD - YI_HEADER)
        length = YI_PAYLOAD - YI_HEADER;
    out[0] = YI_HEADER;
    out[1] = 0x80 | (fid & 1); /* End of header, plus the frame ID. */
    if (offset + length == FRAME_BYTES)
        out[1] |= 0x02; /* EOF */
    for (i = 0; i < length; ++i)
        out[YI_HEADER + i] = frame[offset + i];
    return YI_HEADER + length;
}
