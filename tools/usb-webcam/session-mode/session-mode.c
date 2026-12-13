#include "session-mode.h"

static int valid_ops(const struct session_state *state,
                     const struct session_ops *ops)
{
    return state != 0 && ops != 0 && ops->preflight != 0 &&
           ops->switch_exclusive != 0;
}

static int transition(struct session_state *state,
                      const struct session_ops *ops,
                      enum session_mode target)
{
    enum session_mode previous = state->owner;
    enum session_op_result result;

    /* Preflight must not alter hardware or transfer resource ownership. */
    if (!ops->preflight(ops->context, target))
        return 0;

    result = ops->switch_exclusive(ops->context, target);
    if (result == SESSION_OP_CONFIRMED) {
        state->owner = target;
        return 1;
    }
    if (result == SESSION_OP_UNCHANGED)
        return 0;

    /*
     * A late/ambiguous failure cannot be reported as the old mode. Try to
     * restore only a previously confirmed owner, and trust only confirmation.
     */
    if (previous != SESSION_UNKNOWN &&
        ops->preflight(ops->context, previous) &&
        ops->switch_exclusive(ops->context, previous) == SESSION_OP_CONFIRMED) {
        state->owner = previous;
    } else {
        state->owner = SESSION_UNKNOWN;
    }
    return 0;
}

int session_mode_init(struct session_state *state,
                      const struct session_ops *ops)
{
    if (!valid_ops(state, ops))
        return 0;

    /* Do not inherit a prior logical decision across session restart. */
    state->owner = SESSION_UNKNOWN;
    state->initialized = 0;
    if (!transition(state, ops, SESSION_FILES))
        return 0;
    state->initialized = 1;
    return 1;
}

int session_mode_handle(struct session_state *state,
                        const struct session_ops *ops,
                        enum session_event event)
{
    if (!valid_ops(state, ops) || !state->initialized)
        return 0;

    switch (event) {
    case SESSION_MANUAL_FILES:
        return state->owner == SESSION_FILES
                   ? 1
                   : transition(state, ops, SESSION_FILES);
    case SESSION_MANUAL_WEBCAM:
        return state->owner == SESSION_WEBCAM
                   ? 1
                   : transition(state, ops, SESSION_WEBCAM);
    case SESSION_VBUS_ATTACH:
    case SESSION_VBUS_DETACH:
        /* Cable state is observational, never a mode-selection input. */
        return 1;
    default:
        return 0;
    }
}
