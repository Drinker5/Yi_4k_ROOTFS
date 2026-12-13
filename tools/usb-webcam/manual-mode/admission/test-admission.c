#include "admission.h"
#include <assert.h>
#include <stdio.h>
int main(void)
{
    admission a;
    /* Delivered before enqueue returns. */
    assert(admission_init(&a, 1));
    assert(admission_arm_uvc(&a, 1));
    assert(admission_connect_begin(&a, 1) == ADMISSION_UVC);
    assert(!admission_arm_uvc(&a, 1));
    assert(admission_connect_begin(&a, 1) == ADMISSION_NONE);
    assert(admission_claim(&a, 1) == ADMISSION_UVC);
    assert(admission_connect_finish(&a, 1));
    assert(admission_claim(&a, 1) == ADMISSION_NONE);
    /* Producer returns before delivery. */
    assert(admission_init(&a, 1));
    assert(admission_connect_begin(&a, 1) == ADMISSION_FILES);
    assert(!admission_arm_uvc(&a, 1));
    assert(admission_connect_finish(&a, 1));
    assert(admission_claim(&a, 1) == ADMISSION_FILES);
    assert(admission_claim(&a, 1) == ADMISSION_NONE);
    /* Full queue. */
    assert(admission_init(&a, 1));
    assert(admission_connect_begin(&a, 1) == ADMISSION_FILES);
    assert(!admission_connect_finish(&a, 0));
    assert(admission_claim(&a, 1) == ADMISSION_NONE);
    assert(!admission_arm_uvc(&a, 1));
    assert(admission_connect_begin(&a, 1) == ADMISSION_NONE);
    /* Unknown/stale delivery closes even a pending valid selection. */
    assert(admission_init(&a, 1));
    assert(admission_arm_uvc(&a, 1));
    assert(admission_connect_begin(&a, 1) == ADMISSION_UVC);
    assert(admission_claim(&a, 0) == ADMISSION_NONE);
    assert(!admission_connect_finish(&a, 1));
    assert(admission_claim(&a, 1) == ADMISSION_NONE);
    /* Contradictory delivered-then-failed: cannot undo the prior claim. */
    assert(admission_init(&a, 1));
    assert(admission_connect_begin(&a, 1) == ADMISSION_FILES);
    assert(admission_claim(&a, 1) == ADMISSION_FILES);
    assert(!admission_connect_finish(&a, 0));
    assert(admission_claim(&a, 1) == ADMISSION_NONE);
    assert(!admission_arm_uvc(&a, 1));
    assert(!admission_init(&a, 0));
    assert(admission_connect_begin(&a, 1) == ADMISSION_NONE);
    puts("admission interleavings PASS");
    return 0;
}
