#ifndef YI_TEST_PATTERN_H
#define YI_TEST_PATTERN_H

enum { WIDTH = 160, HEIGHT = 120, FRAME_BYTES = WIDTH * HEIGHT * 2 };

/* YUY2 black and white, displaying the frame number modulo 10000. */
static inline void render_frame(unsigned char *frame, unsigned long number)
{
    static const unsigned char glyphs[10][5] = {
        {7, 5, 5, 5, 7}, {2, 6, 2, 2, 7}, {7, 1, 7, 4, 7},
        {7, 1, 7, 1, 7}, {5, 5, 7, 1, 1}, {7, 4, 7, 1, 7},
        {7, 4, 7, 5, 7}, {7, 1, 1, 1, 1}, {7, 5, 7, 5, 7},
        {7, 5, 7, 1, 7}
    };
    enum { SCALE = 6, DIGITS = 4 };
    const int left = (WIDTH - (4 * DIGITS - 1) * SCALE) / 2;
    const int top = (HEIGHT - 5 * SCALE) / 2;
    const unsigned char *glyph;
    int i, digit, x, y, pixel;

    for (i = 0; i < FRAME_BYTES; i += 2) {
        frame[i] = 16;
        frame[i + 1] = 128;
    }

    for (digit = DIGITS - 1; digit >= 0; --digit) {
        glyph = glyphs[number % 10];
        number /= 10;
        for (y = 0; y < 5 * SCALE; ++y) {
            for (x = 0; x < 3 * SCALE; ++x) {
                if (glyph[y / SCALE] & (4 >> (x / SCALE))) {
                    pixel = (top + y) * WIDTH + left + digit * 4 * SCALE + x;
                    frame[2 * pixel] = 235;
                }
            }
        }
    }
}

#endif
