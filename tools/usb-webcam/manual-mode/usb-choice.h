/* Isolated policy adapter model; inputs are not hardware observations. */
#ifndef YI_USB_CHOICE_H
#define YI_USB_CHOICE_H

#include <stdint.h>

enum usb_backend { USB_FILES = 0, USB_WEBCAM = 1 };
enum usb_choice_result { USB_CHOICE_REJECTED = 0, USB_CHOICE_ACCEPTED = 1 };
enum usb_start_action { USB_START_NONE = 0, USB_START_FILES, USB_START_WEBCAM };

struct usb_choice {
    enum usb_backend selected;
    uint64_t active_session;
    uint64_t last_started_session;
    int post_boot_confirmed;
    int cable_absent_confirmed;
    int usb_idle_confirmed;
};

/* Confirmation flags are trusted boundary inputs, never inferred from VBUS. */
void usb_choice_init(struct usb_choice *choice);
enum usb_choice_result usb_choice_confirm_boot(
    struct usb_choice *choice, int post_boot, int cable_absent, int usb_idle);
enum usb_choice_result usb_choice_select(
    struct usb_choice *choice, enum usb_backend backend);
enum usb_start_action usb_choice_attach(struct usb_choice *choice,
                                        uint64_t session_id);
/* Only caller-supplied confirmed detach ends a session; no release is synthesized. */
enum usb_choice_result usb_choice_confirm_detach(
    struct usb_choice *choice, uint64_t session_id);

#endif
