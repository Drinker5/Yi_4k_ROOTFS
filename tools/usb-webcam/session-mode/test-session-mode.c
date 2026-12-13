#include "session-mode.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

#define TRACE_CAPACITY 16

enum trace_operation { TRACE_PREFLIGHT, TRACE_SWITCH };

struct trace_entry {
    enum trace_operation operation;
    enum session_mode target;
};

struct mock {
    enum session_mode hardware_owner;
    int preflight_ok[3];
    enum session_op_result next_switch;
    enum session_op_result next_restore;
    int fail_restore;
    struct trace_entry trace[TRACE_CAPACITY];
    int trace_count;
};

static void record(struct mock *mock, enum trace_operation operation,
                   enum session_mode target)
{
    assert(mock->trace_count < TRACE_CAPACITY);
    mock->trace[mock->trace_count].operation = operation;
    mock->trace[mock->trace_count].target = target;
    mock->trace_count++;
}

static void assert_trace(const struct mock *mock,
                         const struct trace_entry *expected, int count)
{
    int i;
    assert(mock->trace_count == count);
    for (i = 0; i < count; i++) {
        assert(mock->trace[i].operation == expected[i].operation);
        assert(mock->trace[i].target == expected[i].target);
    }
}

static void clear_trace(struct mock *mock)
{
    mock->trace_count = 0;
}

static int mock_preflight(void *context, enum session_mode target)
{
    struct mock *mock = context;
    assert(target == SESSION_FILES || target == SESSION_WEBCAM);
    record(mock, TRACE_PREFLIGHT, target);
    return mock->preflight_ok[target];
}

static enum session_op_result mock_switch(void *context,
                                          enum session_mode target)
{
    struct mock *mock = context;
    enum session_op_result result;

    record(mock, TRACE_SWITCH, target);
    if (mock->hardware_owner == SESSION_UNKNOWN && target != SESSION_FILES)
        return SESSION_OP_UNCERTAIN;

    if (target == SESSION_FILES && mock->fail_restore) {
        mock->fail_restore = 0;
        return SESSION_OP_UNCERTAIN;
    }
    if (mock->hardware_owner != SESSION_FILES && target == SESSION_FILES) {
        result = mock->next_restore;
        mock->next_restore = SESSION_OP_CONFIRMED;
    } else {
        result = mock->next_switch;
        mock->next_switch = SESSION_OP_CONFIRMED;
    }

    if (result == SESSION_OP_CONFIRMED)
        mock->hardware_owner = target;
    else if (result == SESSION_OP_UNCERTAIN)
        mock->hardware_owner = SESSION_UNKNOWN;
    return result;
}

static struct session_ops operations(struct mock *mock)
{
    struct session_ops ops;
    ops.context = mock;
    ops.preflight = mock_preflight;
    ops.switch_exclusive = mock_switch;
    return ops;
}

static struct mock fresh_mock(void)
{
    struct mock mock;
    memset(&mock, 0, sizeof(mock));
    mock.hardware_owner = SESSION_FILES;
    mock.preflight_ok[SESSION_FILES] = 1;
    mock.preflight_ok[SESSION_WEBCAM] = 1;
    mock.next_switch = SESSION_OP_CONFIRMED;
    mock.next_restore = SESSION_OP_CONFIRMED;
    return mock;
}

static void test_manual_select_return_and_restart(void)
{
    static const struct trace_entry webcam_trace[] = {
        { TRACE_PREFLIGHT, SESSION_WEBCAM },
        { TRACE_SWITCH, SESSION_WEBCAM }
    };
    static const struct trace_entry files_trace[] = {
        { TRACE_PREFLIGHT, SESSION_FILES },
        { TRACE_SWITCH, SESSION_FILES }
    };
    struct session_state state;
    struct mock mock = fresh_mock();
    struct session_ops ops = operations(&mock);

    assert(session_mode_init(&state, &ops));
    assert(state.owner == SESSION_FILES);
    clear_trace(&mock);
    assert(session_mode_handle(&state, &ops, SESSION_MANUAL_WEBCAM));
    assert(state.owner == SESSION_WEBCAM);
    assert_trace(&mock, webcam_trace, 2);

    clear_trace(&mock);
    assert(session_mode_handle(&state, &ops, SESSION_MANUAL_WEBCAM));
    assert_trace(&mock, 0, 0);

    clear_trace(&mock);
    assert(session_mode_handle(&state, &ops, SESSION_MANUAL_FILES));
    assert(state.owner == SESSION_FILES);
    assert_trace(&mock, files_trace, 2);

    mock.hardware_owner = SESSION_WEBCAM;
    clear_trace(&mock);
    assert(session_mode_init(&state, &ops));
    assert(state.owner == SESSION_FILES);
    assert(mock.hardware_owner == SESSION_FILES);
    assert_trace(&mock, files_trace, 2);
}

static void test_vbus_does_not_select(void)
{
    struct session_state state;
    struct mock mock = fresh_mock();
    struct session_ops ops = operations(&mock);

    assert(session_mode_init(&state, &ops));
    clear_trace(&mock);
    assert(session_mode_handle(&state, &ops, SESSION_VBUS_ATTACH));
    assert(session_mode_handle(&state, &ops, SESSION_VBUS_DETACH));
    assert(state.owner == SESSION_FILES);
    assert_trace(&mock, 0, 0);
}

static void test_preflight_and_unchanged_late_refusal(void)
{
    static const struct trace_entry early_refusal[] = {
        { TRACE_PREFLIGHT, SESSION_WEBCAM }
    };
    static const struct trace_entry late_refusal[] = {
        { TRACE_PREFLIGHT, SESSION_WEBCAM },
        { TRACE_SWITCH, SESSION_WEBCAM }
    };
    struct session_state state;
    struct mock mock = fresh_mock();
    struct session_ops ops = operations(&mock);

    assert(session_mode_init(&state, &ops));
    clear_trace(&mock);
    mock.preflight_ok[SESSION_WEBCAM] = 0;
    assert(!session_mode_handle(&state, &ops, SESSION_MANUAL_WEBCAM));
    assert(state.owner == SESSION_FILES);
    assert(mock.hardware_owner == SESSION_FILES);
    assert_trace(&mock, early_refusal, 1);

    mock.preflight_ok[SESSION_WEBCAM] = 1;
    mock.next_switch = SESSION_OP_UNCHANGED;
    clear_trace(&mock);
    assert(!session_mode_handle(&state, &ops, SESSION_MANUAL_WEBCAM));
    assert(state.owner == SESSION_FILES);
    assert(mock.hardware_owner == SESSION_FILES);
    assert_trace(&mock, late_refusal, 2);
}

static void test_ambiguous_failure_restore_and_safe_unknown(void)
{
    static const struct trace_entry recovery_trace[] = {
        { TRACE_PREFLIGHT, SESSION_WEBCAM },
        { TRACE_SWITCH, SESSION_WEBCAM },
        { TRACE_PREFLIGHT, SESSION_FILES },
        { TRACE_SWITCH, SESSION_FILES }
    };
    struct session_state state;
    struct mock mock = fresh_mock();
    struct session_ops ops = operations(&mock);

    assert(session_mode_init(&state, &ops));
    clear_trace(&mock);
    mock.next_switch = SESSION_OP_UNCERTAIN;
    assert(!session_mode_handle(&state, &ops, SESSION_MANUAL_WEBCAM));
    assert(state.owner == SESSION_FILES);
    assert(mock.hardware_owner == SESSION_FILES);
    assert_trace(&mock, recovery_trace, 4);

    mock.hardware_owner = SESSION_FILES;
    mock.next_switch = SESSION_OP_UNCERTAIN;
    mock.fail_restore = 1;
    clear_trace(&mock);
    assert(!session_mode_handle(&state, &ops, SESSION_MANUAL_WEBCAM));
    assert(state.owner == SESSION_UNKNOWN);
    assert(mock.hardware_owner == SESSION_UNKNOWN);
    assert_trace(&mock, recovery_trace, 4);
}

static void test_failed_default_is_not_claimed_as_files(void)
{
    struct session_state state;
    struct mock mock = fresh_mock();
    struct session_ops ops = operations(&mock);

    mock.preflight_ok[SESSION_FILES] = 0;
    assert(!session_mode_init(&state, &ops));
    assert(state.owner == SESSION_UNKNOWN);
    assert(!state.initialized);
}

int main(void)
{
    test_manual_select_return_and_restart();
    test_vbus_does_not_select();
    test_preflight_and_unchanged_late_refusal();
    test_ambiguous_failure_restore_and_safe_unknown();
    test_failed_default_is_not_claimed_as_files();
    puts("session-mode model: 5 scenarios passed");
    return 0;
}
