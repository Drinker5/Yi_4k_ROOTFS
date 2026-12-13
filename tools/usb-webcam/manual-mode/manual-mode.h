#ifndef YI_MANUAL_MODE_H
#define YI_MANUAL_MODE_H
#include "usb-choice.h"

/* All calls and callbacks must be serialized by the integrator. */
struct manual_mode {
    struct usb_choice choice;
    void (*menu_accepted)(enum usb_backend backend, void *ctx);
    void (*start_backend)(enum usb_start_action action, void *ctx);
    void *ctx;
};
void manual_mode_init(struct manual_mode *m,
                      void (*menu_accepted)(enum usb_backend, void *),
                      void (*start_backend)(enum usb_start_action, void *),
                      void *ctx);
int manual_mode_ready(struct manual_mode *m, int post_boot, int cable_absent, int usb_idle);
int manual_mode_select(struct manual_mode *m, enum usb_backend backend);
enum usb_start_action manual_mode_connect(struct manual_mode *m, uint64_t session_id);
int manual_mode_detach(struct manual_mode *m, uint64_t session_id);
#endif
