#ifndef YI_ADMISSION_H
#define YI_ADMISSION_H
#include <stdatomic.h>
#include <stdint.h>

/* One instance in shared RAM; never copy it after initialization. */
typedef struct { _Alignas(4) _Atomic uint32_t state; } admission;
enum admission_mode { ADMISSION_NONE = 0, ADMISSION_FILES, ADMISSION_UVC };

/* Offline only, before GUI/producer/consumer can access the object.
 * valid means verified normal postboot session and idle. */
int admission_init(admission *a, int valid);
/* GUI may indicate selection only after a true return. */
int admission_arm_uvc(admission *a, int runtime_valid_idle);
/* The unique earliest CONNECT producer calls begin before class or queue. */
enum admission_mode admission_connect_begin(admission *a, int runtime_valid);
/* Exactly once for the successful begin, after the stock queue attempt. */
int admission_connect_finish(admission *a, int queued);
/* Only for a proven fresh delivery matching the unique begin. */
enum admission_mode admission_claim(admission *a, int matching_fresh_delivery);
#endif
