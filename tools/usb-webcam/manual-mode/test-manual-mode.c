#include "manual-mode.h"
#include <assert.h>
#include <stdio.h>

struct calls { int menus; int starts; enum usb_start_action last; };
static void menu(enum usb_backend b, void *p) {
    struct calls *c = p; assert(b == USB_WEBCAM || b == USB_FILES); c->menus++;
}
static void start(enum usb_start_action a, void *p) {
    struct calls *c = p; c->starts++; c->last = a;
}
int main(void) {
    struct manual_mode m;
    struct calls c = {0, 0, USB_START_NONE};
    manual_mode_init(&m, menu, start, &c);
    assert(!manual_mode_select(&m, USB_WEBCAM) && c.menus == 0);
    assert(manual_mode_connect(&m, 1) == USB_START_FILES && c.starts == 1);
    assert(!manual_mode_select(&m, USB_WEBCAM));
    assert(manual_mode_connect(&m, 1) == USB_START_NONE);
    assert(!manual_mode_detach(&m, 2));
    assert(manual_mode_detach(&m, 1));
    assert(!manual_mode_select(&m, USB_WEBCAM));
    assert(!manual_mode_ready(&m, 1, 1, 0));
    assert(manual_mode_ready(&m, 1, 1, 1));
    assert(manual_mode_select(&m, USB_WEBCAM) && c.menus == 1 && c.starts == 1);
    assert(manual_mode_connect(&m, 1) == USB_START_NONE);
    assert(manual_mode_connect(&m, 2) == USB_START_WEBCAM && c.starts == 2);
    assert(!manual_mode_select(&m, USB_FILES) && c.menus == 1);
    assert(manual_mode_connect(&m, 3) == USB_START_NONE && c.starts == 2);
    assert(manual_mode_detach(&m, 2));
    assert(manual_mode_ready(&m, 1, 1, 1));
    assert(manual_mode_select(&m, USB_FILES) && c.menus == 2);
    assert(manual_mode_connect(&m, 3) == USB_START_FILES && c.starts == 3);
    puts("manual-mode scenarios PASS");
    return 0;
}
