#include "manual-mode.h"

void manual_mode_init(struct manual_mode *m,
                      void (*menu_accepted)(enum usb_backend, void *),
                      void (*start_backend)(enum usb_start_action, void *),
                      void *ctx)
{
    if (!m) return;
    usb_choice_init(&m->choice);
    m->menu_accepted = menu_accepted;
    m->start_backend = start_backend;
    m->ctx = ctx;
}

int manual_mode_ready(struct manual_mode *m, int boot, int absent, int idle)
{
    return m && usb_choice_confirm_boot(&m->choice, boot, absent, idle);
}

int manual_mode_select(struct manual_mode *m, enum usb_backend backend)
{
    if (!m || usb_choice_select(&m->choice, backend) != USB_CHOICE_ACCEPTED)
        return 0;
    if (m->menu_accepted) m->menu_accepted(backend, m->ctx);
    return 1;
}

enum usb_start_action manual_mode_connect(struct manual_mode *m, uint64_t session)
{
    enum usb_start_action action;
    if (!m) return USB_START_NONE;
    action = usb_choice_attach(&m->choice, session);
    if (action != USB_START_NONE && m->start_backend)
        m->start_backend(action, m->ctx);
    return action;
}

int manual_mode_detach(struct manual_mode *m, uint64_t session)
{
    return m && usb_choice_confirm_detach(&m->choice, session);
}
