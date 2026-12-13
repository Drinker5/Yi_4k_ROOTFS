#include "session-fence.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

struct mock {
    enum session_mode owner;
    int preflight_calls;
    int activate_calls;
    int delivered;
    int preflight_ok;
    int activate_ok;
    int competing_owner;
};

static int mock_preflight(void *context, enum session_mode target)
{
    struct mock *mock = context;
    mock->preflight_calls++;
    return mock->preflight_ok && !mock->competing_owner &&
           (target == SESSION_FILES || target == SESSION_WEBCAM);
}

static int mock_activate(void *context, enum session_mode target)
{
    struct mock *mock = context;
    mock->activate_calls++;
    if (mock->competing_owner || !mock->activate_ok)
        return 0;
    mock->owner = target;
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

static struct mock fresh_mock(void)
{
    struct mock mock;
    memset(&mock, 0, sizeof(mock));
    mock.owner = SESSION_FILES;
    mock.preflight_ok = 1;
    mock.activate_ok = 1;
    return mock;
}

static void release_all(struct session_fence *fence)
{
    uint32_t generation = fence->generation;
    assert(session_fence_confirm_release_part(fence, generation,
                                              SESSION_RELEASE_BACKEND_STOP));
    assert(fence->owner == SESSION_UNKNOWN);
    assert(session_fence_confirm_release_part(fence, generation,
                                              SESSION_RELEASE_BUFFER_FREE));
    assert(session_fence_confirm_release_part(fence, generation,
                                              SESSION_RELEASE_DATA_DRAIN));
    assert(session_fence_confirm_release_part(fence, generation,
                                              SESSION_RELEASE_IRQ_HANDOFF));
    assert(session_fence_confirm_release_part(fence, generation,
                                              SESSION_RELEASE_PHY_HANDOFF));
    assert(session_fence_confirm_release_part(fence, generation,
                                              SESSION_RELEASE_UDC_DETACH));
    assert(session_fence_confirm_released(fence, generation));
}

static void assert_blocked_events(struct session_fence *fence, uint32_t origin,
                                  struct session_fence_ops *ops,
                                  struct mock *mock)
{
    int delivered = mock->delivered;
    assert(!session_fence_route_usb_event(fence, origin, SESSION_USB_CONNECT,
                                          ops));
    assert(!session_fence_route_usb_event(fence, origin, SESSION_USB_CONFIGURE,
                                          ops));
    assert(mock->delivered == delivered);
}

static void test_stale_events_fenced_around_release_and_owner_ack(void)
{
    struct session_fence fence;
    struct mock mock = fresh_mock();
    struct session_fence_ops ops = operations(&mock);
    uint32_t old_generation = 10;

    assert(session_fence_init(&fence, old_generation, SESSION_FILES));
    assert(session_fence_begin_manual(&fence, SESSION_WEBCAM));
    assert(fence.generation == old_generation + 1);
    assert(fence.owner == SESSION_FILES); /* intent alone does not release */
    assert_blocked_events(&fence, old_generation, &ops, &mock);
    assert_blocked_events(&fence, fence.generation, &ops, &mock);

    release_all(&fence);
    assert(fence.owner == SESSION_UNKNOWN); /* RELEASED is not new ownership */
    assert_blocked_events(&fence, old_generation, &ops, &mock);
    assert_blocked_events(&fence, fence.generation, &ops, &mock);
    assert(mock.preflight_calls == 0 && mock.activate_calls == 0);

    assert(session_fence_activate(&fence, &ops));
    assert(mock.preflight_calls == 1 && mock.activate_calls == 1);
    assert(fence.owner == SESSION_UNKNOWN);
    assert(!session_fence_ack_new_owner(&fence, old_generation,
                                        SESSION_WEBCAM));
    assert(!session_fence_ack_new_owner(&fence, fence.generation,
                                        SESSION_FILES));
    assert_blocked_events(&fence, fence.generation, &ops, &mock);
    assert(session_fence_ack_new_owner(&fence, fence.generation,
                                       SESSION_WEBCAM));
    assert(!session_fence_route_usb_event(&fence, old_generation,
                                          SESSION_USB_CONNECT, &ops));
    assert(!session_fence_route_usb_event(&fence, old_generation,
                                          SESSION_USB_CONFIGURE, &ops));
    assert(session_fence_route_usb_event(&fence, fence.generation,
                                         SESSION_USB_CONNECT, &ops));
    assert(session_fence_route_usb_event(&fence, fence.generation,
                                         SESSION_USB_CONFIGURE, &ops));
    assert(mock.delivered == 2);
}

static void test_invalid_release_ack_and_competing_owner_fail_closed(void)
{
    struct session_fence fence;
    struct mock mock = fresh_mock();
    struct session_fence_ops ops = operations(&mock);
    uint32_t generation;

    assert(session_fence_init(&fence, 20, SESSION_FILES));
    assert(session_fence_begin_manual(&fence, SESSION_WEBCAM));
    generation = fence.generation;
    assert(!session_fence_confirm_release_part(
        &fence, generation - 1, SESSION_RELEASE_BACKEND_STOP));
    assert(!session_fence_confirm_released(&fence, generation));
    assert(!session_fence_confirm_release_part(
        &fence, generation, (enum session_release_part)(1u << 20)));
    assert(!session_fence_confirm_release_part(
        &fence, generation, (enum session_release_part)3));
    assert(!session_fence_confirm_released(&fence, generation));
    assert(fence.owner == SESSION_FILES);
    assert(mock.preflight_calls == 0 && mock.activate_calls == 0);
    assert(!session_fence_activate(&fence, &ops));

    release_all(&fence);
    mock.competing_owner = 1;
    assert(!session_fence_activate(&fence, &ops));
    assert(mock.preflight_calls == 1 && mock.activate_calls == 0);
    assert(fence.owner == SESSION_UNKNOWN);
    assert(!session_fence_ack_new_owner(&fence, generation, SESSION_WEBCAM));
}

static void test_return_to_files_uses_same_release_gate(void)
{
    struct session_fence fence;
    struct mock mock = fresh_mock();
    struct session_fence_ops ops = operations(&mock);
    uint32_t generation;

    assert(session_fence_init(&fence, 30, SESSION_WEBCAM));
    mock.owner = SESSION_WEBCAM;
    assert(session_fence_begin_manual(&fence, SESSION_FILES));
    generation = fence.generation;
    assert(!session_fence_activate(&fence, &ops));
    release_all(&fence);
    assert(session_fence_activate(&fence, &ops));
    assert(fence.owner == SESSION_UNKNOWN);
    assert(session_fence_ack_new_owner(&fence, generation, SESSION_FILES));
    assert(fence.owner == SESSION_FILES && fence.owner_acknowledged);
}

static void test_reset_and_timeout_do_not_confirm_mode(void)
{
    struct session_fence fence;

    assert(session_fence_init(&fence, 40, SESSION_FILES));
    assert(session_fence_begin_manual(&fence, SESSION_WEBCAM));
    assert(session_fence_reset(&fence, 42));
    assert(fence.owner == SESSION_UNKNOWN);
    assert(!fence.owner_acknowledged && !fence.released);
    assert(!session_fence_confirm_released(&fence, 42));
    assert(!session_fence_begin_manual(&fence, SESSION_FILES));

    assert(session_fence_init(&fence, 43, SESSION_FILES));
    assert(session_fence_begin_manual(&fence, SESSION_WEBCAM));
    session_fence_timeout(&fence);
    assert(fence.owner == SESSION_UNKNOWN);
    assert(!fence.owner_acknowledged && !fence.released);
}

int main(void)
{
    test_stale_events_fenced_around_release_and_owner_ack();
    test_invalid_release_ack_and_competing_owner_fail_closed();
    test_return_to_files_uses_same_release_gate();
    test_reset_and_timeout_do_not_confirm_mode();
    puts("session-fence model: 4 scenarios passed");
    return 0;
}
