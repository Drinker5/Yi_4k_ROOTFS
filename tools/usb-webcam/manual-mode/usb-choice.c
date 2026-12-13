#include "usb-choice.h"

void usb_choice_init(struct usb_choice *choice)
{
    if (choice == 0)
        return;
    choice->selected = USB_FILES;
    choice->active_session = 0;
    choice->last_started_session = 0;
    choice->post_boot_confirmed = 0;
    choice->cable_absent_confirmed = 0;
    choice->usb_idle_confirmed = 0;
}

enum usb_choice_result usb_choice_confirm_boot(
    struct usb_choice *choice, int post_boot, int cable_absent, int usb_idle)
{
    if (choice == 0 || !post_boot || !cable_absent || !usb_idle ||
        choice->active_session != 0)
        return USB_CHOICE_REJECTED;
    choice->post_boot_confirmed = 1;
    choice->cable_absent_confirmed = 1;
    choice->usb_idle_confirmed = 1;
    return USB_CHOICE_ACCEPTED;
}

enum usb_choice_result usb_choice_select(
    struct usb_choice *choice, enum usb_backend backend)
{
    if (choice == 0 || (backend != USB_FILES && backend != USB_WEBCAM) ||
        !choice->post_boot_confirmed || !choice->cable_absent_confirmed ||
        !choice->usb_idle_confirmed || choice->active_session != 0)
        return USB_CHOICE_REJECTED;
    choice->selected = backend;
    return USB_CHOICE_ACCEPTED;
}

enum usb_start_action usb_choice_attach(struct usb_choice *choice,
                                        uint64_t session_id)
{
    if (choice == 0 || session_id == 0 || choice->active_session != 0 ||
        session_id <= choice->last_started_session)
        return USB_START_NONE;
    choice->active_session = session_id;
    choice->last_started_session = session_id;
    choice->cable_absent_confirmed = 0;
    choice->usb_idle_confirmed = 0;
    return choice->selected == USB_WEBCAM ? USB_START_WEBCAM : USB_START_FILES;
}

enum usb_choice_result usb_choice_confirm_detach(
    struct usb_choice *choice, uint64_t session_id)
{
    if (choice == 0 || session_id == 0 ||
        choice->active_session != session_id)
        return USB_CHOICE_REJECTED;
    choice->active_session = 0;
    choice->cable_absent_confirmed = 1;
    return USB_CHOICE_ACCEPTED;
}
