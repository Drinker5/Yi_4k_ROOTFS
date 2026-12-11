#ifndef YI_BULK_UVC_H
#define YI_BULK_UVC_H

enum {
    YI_FPS = 5, YI_INTERVAL = 10000000 / YI_FPS,
    YI_PAYLOAD = 512, YI_HEADER = 2,
    YI_PROBE_BYTES = 26, YI_DESCRIPTOR_BYTES = 150,
    YI_PROBE = 1, YI_COMMIT = 2
};

/* The USB controller assigns interface and endpoint numbers at bind time. */
void yi_uvc_descriptors(unsigned char *out, unsigned char control,
                        unsigned char stream, unsigned char endpoint,
                        unsigned int max_packet);

struct yi_uvc_setup {
    unsigned int type, request, value, index, length;
};

/*
 * The reply buffer holds at least YI_PROBE_BYTES. Return the EP0 data stage
 * length, or -1 to stall. A nonzero set_selector requests an OUT transfer
 * whose completion must be passed to yi_uvc_accept.
 */
int yi_uvc_stream_setup(const struct yi_uvc_setup *setup,
                        unsigned int stream_interface, unsigned char *out,
                        unsigned char *set_selector);
/* SET_CUR data stage for this single advertised format. */
int yi_uvc_accept(unsigned int selector, const unsigned char *data,
                  unsigned int length);
/* A transfer contains one payload header, followed by part of one frame. */
unsigned int yi_uvc_payload(unsigned char *out, const unsigned char *frame,
                            unsigned int offset, unsigned int fid);

#endif
