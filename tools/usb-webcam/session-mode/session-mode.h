/* Portable offline contract model; not a device driver or UI implementation. */
#ifndef YI_SESSION_MODE_H
#define YI_SESSION_MODE_H

enum session_mode {
    SESSION_FILES = 0,
    SESSION_WEBCAM = 1,
    SESSION_UNKNOWN = 2
};

enum session_event {
    SESSION_MANUAL_FILES,
    SESSION_MANUAL_WEBCAM,
    SESSION_VBUS_ATTACH,
    SESSION_VBUS_DETACH
};

enum session_op_result {
    /* The requested mode is confirmed as the exclusive USB owner. */
    SESSION_OP_CONFIRMED,
    /* Operation refused without changing the existing owner. */
    SESSION_OP_UNCHANGED,
    /* Ownership may have changed; the previous owner is not assumed. */
    SESSION_OP_UNCERTAIN
};

struct session_ops {
    void *context;
    /* Side-effect-free capability/availability/exclusive-owner preflight. */
    int (*preflight)(void *context, enum session_mode target);
    /*
     * Perform an exclusive transition. Never report CONFIRMED until the
     * previous owner is released and the target is confirmed as sole owner.
     */
    enum session_op_result (*switch_exclusive)(
        void *context, enum session_mode target);
};

struct session_state {
    enum session_mode owner;
    int initialized;
};

/* Every initialization explicitly requests the stock Files mode. */
int session_mode_init(struct session_state *state,
                      const struct session_ops *ops);

/* Only manual selection events can request a mode transition. */
int session_mode_handle(struct session_state *state,
                        const struct session_ops *ops,
                        enum session_event event);

#endif
