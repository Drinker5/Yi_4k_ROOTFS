#include "session-fence.h"

#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

struct mock {
    int preflight_calls;
    int activate_calls;
    int delivered;
    int fail_next_activation;
    int competing_owner;
};

static int mock_preflight(void *context, enum session_mode target)
{
    struct mock *mock = context;
    mock->preflight_calls++;
    return !mock->competing_owner &&
           (target == SESSION_FILES || target == SESSION_WEBCAM);
}

static int mock_activate(void *context, enum session_mode target)
{
    struct mock *mock = context;
    assert(target == SESSION_FILES || target == SESSION_WEBCAM);
    mock->activate_calls++;
    if (mock->competing_owner)
        return 0;
    if (mock->fail_next_activation) {
        mock->fail_next_activation = 0;
        return 0;
    }
    return 1;
}

static void mock_deliver(void *context, enum session_usb_event event)
{
    struct mock *mock = context;
    assert(event == SESSION_USB_CONNECT || event == SESSION_USB_CONFIGURE);
    mock->delivered++;
}

static struct session_fence_ops operations(struct mock *mock)
{
    struct session_fence_ops ops;
    ops.context = mock;
    ops.preflight = mock_preflight;
    ops.activate_exclusive = mock_activate;
    ops.deliver_usb_event = mock_deliver;
    return ops;
}

static void release_all(struct session_fence *fence,
                        struct session_token token)
{
    assert(session_fence_confirm_release_part(
        fence, token, SESSION_RELEASE_BACKEND_STOP));
    assert(fence->owner == SESSION_UNKNOWN);
    assert(session_fence_confirm_release_part(
        fence, token, SESSION_RELEASE_BUFFER_FREE));
    assert(session_fence_confirm_release_part(
        fence, token, SESSION_RELEASE_DATA_DRAIN));
    assert(session_fence_confirm_release_part(
        fence, token, SESSION_RELEASE_IRQ_HANDOFF));
    assert(session_fence_confirm_release_part(
        fence, token, SESSION_RELEASE_PHY_HANDOFF));
    assert(session_fence_confirm_release_part(
        fence, token, SESSION_RELEASE_UDC_DETACH));
    assert(session_fence_confirm_released(fence, token));
}

static void assert_blocked(struct session_fence *fence,
                           struct session_token token,
                           struct session_fence_ops *ops,
                           struct mock *mock)
{
    int delivered = mock->delivered;
    assert(!session_fence_route_usb_event(
        fence, token, SESSION_USB_CONNECT, ops));
    assert(!session_fence_route_usb_event(
        fence, token, SESSION_USB_CONFIGURE, ops));
    assert(mock->delivered == delivered);
}

static void test_stale_events_fenced_until_current_owner_ack(void)
{
    struct session_fence fence = { 0 };
    struct mock mock = { 0 };
    struct session_fence_ops ops = operations(&mock);
    struct session_token old_token, attempt;

    assert(session_fence_init(&fence, 10, SESSION_FILES));
    old_token = session_fence_current_token(&fence);
    assert(session_fence_begin_manual(&fence, SESSION_WEBCAM));
    attempt = session_fence_current_token(&fence);
    assert(attempt.session_id == old_token.session_id);
    assert(attempt.attempt != old_token.attempt);
    assert(fence.owner == SESSION_FILES); /* intent alone does not release */
    assert_blocked(&fence, old_token, &ops, &mock);
    assert_blocked(&fence, attempt, &ops, &mock);

    release_all(&fence, attempt);
    assert(fence.owner == SESSION_UNKNOWN);
    assert_blocked(&fence, old_token, &ops, &mock);
    assert_blocked(&fence, attempt, &ops, &mock);
    assert(mock.preflight_calls == 0 && mock.activate_calls == 0);

    assert(session_fence_activate(&fence, &ops));
    assert(mock.preflight_calls == 1 && mock.activate_calls == 1);
    assert(fence.owner == SESSION_UNKNOWN);
    assert(!session_fence_ack_new_owner(
        &fence, old_token, SESSION_WEBCAM));
    assert(!session_fence_ack_new_owner(
        &fence, attempt, SESSION_FILES));
    assert_blocked(&fence, attempt, &ops, &mock);
    assert(session_fence_ack_new_owner(
        &fence, attempt, SESSION_WEBCAM));
    assert_blocked(&fence, old_token, &ops, &mock);
    assert(session_fence_route_usb_event(
        &fence, attempt, SESSION_USB_CONNECT, &ops));
    assert(session_fence_route_usb_event(
        &fence, attempt, SESSION_USB_CONFIGURE, &ops));
    assert(mock.delivered == 2);
}

static void test_retry_gets_fresh_attempt_and_rejects_old_ack(void)
{
    struct session_fence fence = { 0 };
    struct mock mock = { 0 };
    struct session_fence_ops ops = operations(&mock);
    struct session_token first, retry;

    assert(session_fence_init(&fence, 20, SESSION_FILES));
    assert(session_fence_begin_manual(&fence, SESSION_WEBCAM));
    first = session_fence_current_token(&fence);
    release_all(&fence, first);
    mock.fail_next_activation = 1;
    assert(!session_fence_activate(&fence, &ops));
    assert(fence.activation_failed && fence.owner == SESSION_UNKNOWN);

    assert(session_fence_retry_manual(&fence));
    retry = session_fence_current_token(&fence);
    assert(retry.session_id == first.session_id);
    assert(retry.attempt != first.attempt);
    assert(!session_fence_confirm_released(&fence, first));
    assert(!session_fence_ack_new_owner(&fence, first, SESSION_WEBCAM));
    assert_blocked(&fence, first, &ops, &mock);
    assert_blocked(&fence, retry, &ops, &mock);

    release_all(&fence, retry);
    assert(session_fence_activate(&fence, &ops));
    assert(!session_fence_ack_new_owner(&fence, first, SESSION_WEBCAM));
    assert_blocked(&fence, retry, &ops, &mock);
    assert(session_fence_ack_new_owner(&fence, retry, SESSION_WEBCAM));
    assert_blocked(&fence, first, &ops, &mock);
    assert(session_fence_route_usb_event(
        &fence, retry, SESSION_USB_CONNECT, &ops));
    assert(mock.delivered == 1);
}

static void test_bad_release_ack_and_competing_owner_fail_closed(void)
{
    struct session_fence fence = { 0 };
    struct mock mock = { 0 };
    struct session_fence_ops ops = operations(&mock);
    struct session_token token, mismatch;

    assert(session_fence_init(&fence, 30, SESSION_FILES));
    assert(session_fence_begin_manual(&fence, SESSION_WEBCAM));
    token = session_fence_current_token(&fence);
    mismatch = token;
    mismatch.session_id--;
    assert(!session_fence_confirm_release_part(
        &fence, mismatch, SESSION_RELEASE_BACKEND_STOP));
    assert(!session_fence_confirm_released(&fence, token));
    assert(!session_fence_confirm_release_part(
        &fence, token, (enum session_release_part)(1u << 20)));
    assert(!session_fence_confirm_release_part(
        &fence, token, (enum session_release_part)3));
    assert(!session_fence_confirm_released(&fence, token));
    assert(fence.owner == SESSION_FILES);
    assert(mock.preflight_calls == 0 && mock.activate_calls == 0);
    assert(!session_fence_activate(&fence, &ops));

    release_all(&fence, token);
    mock.competing_owner = 1;
    assert(!session_fence_activate(&fence, &ops));
    assert(mock.preflight_calls == 1 && mock.activate_calls == 0);
    assert(fence.owner == SESSION_UNKNOWN);
    assert(!session_fence_ack_new_owner(
        &fence, token, SESSION_WEBCAM));
    assert_blocked(&fence, token, &ops, &mock);
}

static void test_return_to_files_uses_same_release_gate(void)
{
    struct session_fence fence = { 0 };
    struct mock mock = { 0 };
    struct session_fence_ops ops = operations(&mock);
    struct session_token token;

    assert(session_fence_init(&fence, 40, SESSION_WEBCAM));
    assert(session_fence_begin_manual(&fence, SESSION_FILES));
    token = session_fence_current_token(&fence);
    assert(!session_fence_activate(&fence, &ops));
    release_all(&fence, token);
    assert(session_fence_activate(&fence, &ops));
    assert(fence.owner == SESSION_UNKNOWN);
    assert(session_fence_ack_new_owner(&fence, token, SESSION_FILES));
    assert(fence.owner == SESSION_FILES && fence.owner_acknowledged);
}

static void test_timeout_reset_and_reused_seed_fail_closed(void)
{
    struct session_fence fence = { 0 };
    struct mock mock = { 0 };
    struct session_fence_ops ops = operations(&mock);
    struct session_token stale;

    assert(session_fence_init(&fence, 50, SESSION_FILES));
    assert(session_fence_begin_manual(&fence, SESSION_WEBCAM));
    stale = session_fence_current_token(&fence);
    session_fence_timeout(&fence);
    assert(fence.owner == SESSION_UNKNOWN && !fence.owner_acknowledged);
    assert(!session_fence_confirm_released(&fence, stale));
    assert(!session_fence_ack_new_owner(
        &fence, stale, SESSION_FILES));
    assert(fence.owner == SESSION_UNKNOWN);
    assert_blocked(&fence, stale, &ops, &mock);

    assert(session_fence_reset(&fence));
    assert(!session_fence_init(&fence, 50, SESSION_FILES));
    assert(fence.owner == SESSION_UNKNOWN && !fence.owner_acknowledged);
    assert(!session_fence_ack_new_owner(
        &fence, stale, SESSION_FILES));
    assert(fence.owner == SESSION_UNKNOWN);
    assert_blocked(&fence, stale, &ops, &mock);
    assert(!session_fence_begin_manual(&fence, SESSION_FILES));

    /* A strictly newer external identity starts a distinct modeled session. */
    assert(session_fence_init(&fence, 51, SESSION_FILES));
    assert(session_fence_begin_manual(&fence, SESSION_WEBCAM));
    assert(!session_fence_ack_new_owner(
        &fence, stale, SESSION_WEBCAM));
    assert_blocked(&fence, stale, &ops, &mock);
}

static void test_bad_seed_and_attempt_exhaustion_fail_closed(void)
{
    struct session_fence fence = { 0 };

    assert(!session_fence_init(&fence, 0, SESSION_FILES));
    assert(fence.owner == SESSION_UNKNOWN);
    assert(session_fence_init(&fence, 60, SESSION_FILES));
    fence.attempt = UINT64_MAX;
    assert(!session_fence_begin_manual(&fence, SESSION_WEBCAM));
    assert(fence.owner == SESSION_FILES);
    assert(!session_fence_reset(&fence));
    assert(fence.poisoned && fence.owner == SESSION_UNKNOWN);
}

int main(void)
{
    test_stale_events_fenced_until_current_owner_ack();
    test_retry_gets_fresh_attempt_and_rejects_old_ack();
    test_bad_release_ack_and_competing_owner_fail_closed();
    test_return_to_files_uses_same_release_gate();
    test_timeout_reset_and_reused_seed_fail_closed();
    test_bad_seed_and_attempt_exhaustion_fail_closed();
    puts("session-fence model: 6 scenarios passed");
    return 0;
}
