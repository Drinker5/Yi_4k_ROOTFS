/* Host-side raw YUY2 source. The frame number is displayed modulo 10000. */
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>

#include "pattern.h"

int main(int argc, char **argv)
{
    static unsigned char frame[FRAME_BYTES];
    if (argc != 3 || argv[1][0] < '0' || argv[1][0] > '9') {
        fprintf(stderr, "Usage: %s FRAME_COUNT OUTPUT.yuy2\n", argv[0]);
        return EXIT_FAILURE;
    }
    char *end;
    errno = 0;
    unsigned long count = strtoul(argv[1], &end, 10);
    if (errno || *end || !count) {
        fprintf(stderr, "Expected a positive decimal frame count\n");
        return EXIT_FAILURE;
    }
    FILE *out = fopen(argv[2], "wb");
    if (!out) {
        perror(argv[2]);
        return EXIT_FAILURE;
    }
    for (unsigned long i = 0; i < count; ++i) {
        render_frame(frame, i);
        if (fwrite(frame, 1, sizeof frame, out) != sizeof frame) {
            perror(argv[2]);
            fclose(out);
            return EXIT_FAILURE;
        }
    }
    if (fclose(out) != 0) {
        perror(argv[2]);
        return EXIT_FAILURE;
    }
    return EXIT_SUCCESS;
}
