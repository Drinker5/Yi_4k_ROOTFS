#include "usb-choice.h"

#include <assert.h>
#include <stdio.h>

int main(void)
{
    struct usb_choice c;
    usb_choice_init(&c);
    assert(c.selected == USB_FILES);
    assert(usb_choice_attach(&c, 1) == USB_START_FILES);
    assert(usb_choice_confirm_boot(&c, 1, 1, 1) == USB_CHOICE_REJECTED);
    assert(usb_choice_confirm_detach(&c, 1) == USB_CHOICE_ACCEPTED);

    /* Confirmed post-boot quiet state enables menu selection, not USB start. */
    assert(usb_choice_confirm_boot(&c, 1, 1, 1) == USB_CHOICE_ACCEPTED);
    assert(usb_choice_select(&c, USB_WEBCAM) == USB_CHOICE_ACCEPTED);
    assert(c.active_session == 0 && c.selected == USB_WEBCAM);
    puts("TRACE default=FILES attach#1=START_FILES menu=WEBCAM(no-start)");

    assert(usb_choice_attach(&c, 2) == USB_START_WEBCAM);
    assert(usb_choice_attach(&c, 2) == USB_START_NONE);
    puts("TRACE attach#2=START_WEBCAM repeat#2=NONE");
    assert(usb_choice_select(&c, USB_FILES) == USB_CHOICE_REJECTED);
    assert(c.selected == USB_WEBCAM);
    assert(usb_choice_confirm_detach(&c, 2) == USB_CHOICE_ACCEPTED);
    assert(usb_choice_confirm_boot(&c, 1, 1, 1) == USB_CHOICE_ACCEPTED);
    assert(usb_choice_select(&c, USB_FILES) == USB_CHOICE_ACCEPTED);
    assert(usb_choice_attach(&c, 3) == USB_START_FILES);
    puts("TRACE unsafe-select=REJECT; confirmed-detach/menu=FILES attach#3=START_FILES");
    return 0;
}
