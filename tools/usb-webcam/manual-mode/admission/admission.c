#include "admission.h"

enum {
    S_FAILED, S_FILES, S_ARMED, S_PENDING_FILES, S_PENDING_UVC,
    S_READY_FILES, S_READY_UVC, S_CLAIMED_PENDING, S_CLAIMED_FINISHED
};
_Static_assert(sizeof(uint32_t) == 4, "32-bit state required");
_Static_assert(_Alignof(admission) >= 4, "aligned shared state required");

int admission_init(admission *a, int valid)
{
    if (!a) return 0;
    atomic_init(&a->state, S_FAILED);
    if (!atomic_is_lock_free(&a->state) || !valid) return 0;
    atomic_store_explicit(&a->state, S_FILES, memory_order_release);
    return 1;
}

int admission_arm_uvc(admission *a, int runtime_valid_idle)
{
    uint32_t expected = S_FILES;
    if (!a || !runtime_valid_idle) return 0;
    return atomic_compare_exchange_strong_explicit(&a->state, &expected, S_ARMED,
                  memory_order_acq_rel, memory_order_acquire);
}

enum admission_mode admission_connect_begin(admission *a, int runtime_valid)
{
    uint32_t s, next;
    if (!a) return ADMISSION_NONE;
    s = atomic_load_explicit(&a->state, memory_order_acquire);
    for (;;) {
        if (s != S_FILES && s != S_ARMED) return ADMISSION_NONE;
        next = !runtime_valid ? S_FAILED :
               (s == S_FILES ? S_PENDING_FILES : S_PENDING_UVC);
        if (atomic_compare_exchange_weak_explicit(&a->state, &s, next,
                    memory_order_acq_rel, memory_order_acquire))
            return next == S_PENDING_FILES ? ADMISSION_FILES :
                   next == S_PENDING_UVC ? ADMISSION_UVC : ADMISSION_NONE;
    }
}

int admission_connect_finish(admission *a, int queued)
{
    uint32_t s, next;
    if (!a) return 0;
    s = atomic_load_explicit(&a->state, memory_order_acquire);
    for (;;) {
        if (s == S_CLAIMED_PENDING) {
            next = queued ? S_CLAIMED_FINISHED : S_FAILED;
            if (atomic_compare_exchange_weak_explicit(&a->state, &s, next,
                        memory_order_acq_rel, memory_order_acquire))
                return queued != 0;
            continue;
        }
        if (s != S_PENDING_FILES && s != S_PENDING_UVC) {
            if (s == S_FAILED) return 0;
            if (atomic_compare_exchange_weak_explicit(&a->state, &s, S_FAILED,
                        memory_order_acq_rel, memory_order_acquire)) return 0;
            continue;
        }
        next = !queued ? S_FAILED :
               (s == S_PENDING_FILES ? S_READY_FILES : S_READY_UVC);
        if (atomic_compare_exchange_weak_explicit(&a->state, &s, next,
                    memory_order_acq_rel, memory_order_acquire))
            return queued != 0;
    }
}

enum admission_mode admission_claim(admission *a, int matching_fresh_delivery)
{
    uint32_t s, next;
    enum admission_mode mode;
    if (!a) return ADMISSION_NONE;
    s = atomic_load_explicit(&a->state, memory_order_acquire);
    for (;;) {
        if (!matching_fresh_delivery) {
            if (s == S_FAILED) return ADMISSION_NONE;
            if (atomic_compare_exchange_weak_explicit(&a->state, &s, S_FAILED,
                    memory_order_acq_rel, memory_order_acquire))
                return ADMISSION_NONE;
            continue;
        }
        if (s != S_PENDING_FILES && s != S_PENDING_UVC &&
            s != S_READY_FILES && s != S_READY_UVC) {
            if (s == S_FAILED) return ADMISSION_NONE;
            if (atomic_compare_exchange_weak_explicit(&a->state, &s, S_FAILED,
                        memory_order_acq_rel, memory_order_acquire))
                return ADMISSION_NONE;
            continue;
        }
        mode = (s == S_PENDING_FILES || s == S_READY_FILES) ?
               ADMISSION_FILES : ADMISSION_UVC;
        next = (s == S_PENDING_FILES || s == S_PENDING_UVC) ?
               S_CLAIMED_PENDING : S_CLAIMED_FINISHED;
        if (atomic_compare_exchange_weak_explicit(&a->state, &s, next,
                    memory_order_acq_rel, memory_order_acquire))
            return mode;
    }
}
