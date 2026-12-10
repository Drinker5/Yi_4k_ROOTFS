/* Host-side raw YUY2 source. The frame number is displayed modulo 10000. */
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>

enum { WIDTH = 160, HEIGHT = 120, SCALE = 6, DIGITS = 4 };

/* Each row is a three-bit mask, most significant bit on the left. */
static const unsigned char glyphs[10][5] = {
    {7, 5, 5, 5, 7}, {2, 6, 2, 2, 7}, {7, 1, 7, 4, 7},
    {7, 1, 7, 1, 7}, {5, 5, 7, 1, 1}, {7, 4, 7, 1, 7},
    {7, 4, 7, 5, 7}, {7, 1, 1, 1, 1}, {7, 5, 7, 5, 7},
    {7, 5, 7, 1, 7}
};

static void render_frame(unsigned char *frame, unsigned long number)
{
    const int left = (WIDTH - (4 * DIGITS - 1) * SCALE) / 2;
    const int top = (HEIGHT - 5 * SCALE) / 2;

    /* Black in limited-range YUY2: Y0, U, Y1, V. */
    for (int i = 0; i < WIDTH * HEIGHT * 2; i += 2) {
        frame[i] = 16;
        frame[i + 1] = 128;
    }

    for (int digit = DIGITS - 1; digit >= 0; --digit) {
        const unsigned char *glyph = glyphs[number % 10];
        number /= 10;
        for (int y = 0; y < 5 * SCALE; ++y) {
            for (int x = 0; x < 3 * SCALE; ++x) {
                if (glyph[y / SCALE] & (4 >> (x / SCALE))) {
                    int pixel = (top + y) * WIDTH + left + digit * 4 * SCALE + x;
                    frame[2 * pixel] = 235;
                }
            }
        }
    }
}

int main(int argc, char **argv)
{
    static unsigned char frame[WIDTH * HEIGHT * 2];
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
