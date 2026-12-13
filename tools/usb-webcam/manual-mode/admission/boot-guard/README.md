# First-session boot guard: source only

This is not a stock binding. Its sticky atomic activity latch is distinct from
the later UI/admission object. The platform must establish storage, initialization
and observation **before either** the earliest CONNECT producer or *every*
independent MSC class/backend path can execute. A static zero initializer is safe
only when the actual cold-boot lifetime and initialization order are proven;
late BSS clearing, warm boot, unobserved earlier activity, shared-memory/core
uncertainty or missing hooks make this proof false. Do not initialize/reinitialize
the guard at AppHandler/UI init. Pass false when the proof is unavailable.
Atomic lock-free status does not prove memory coherence, ordering, placement,
ABI, or suitability for interrupts.

`start` requires independent attestations for ordinary and independent routes
before their side effects **and** coverage of all possible ingress paths.
Relevant static-analysis leads supplied for this version: ordinary CONNECT
`0xa01925d8 → 0xa022f364` then ClassHook(1); independent
`0xa0175704 → 0xa0175980 → 0xa0175bd0` already performs USB initialization,
and one branch at `0xa0175fd8` performs SoftConnect before ClassHook. The
observations must precede those side effects, not merely ClassHook or
`0xa04b4d68`. These two routes are not a proof of all routes or physical
behavior. The caller must attest complete coverage separately; any missing
bit permanently denies the new Webcam path. None of these addresses is a
selected or verified production hook.

The platform must serialize all guard operations, the corresponding admission
operations, and actual MSC/UVC startup against both observed stock paths. Without
that external critical section the checks are not a mutual-exclusion guarantee.
Each MSC entry calls `observe_msc`, whether or not a ClassHook rejected another
path. ClassHook refusal is **not** evidence that SoftConnect or another MSC entry
cannot run. There is no claim of such an integration or of a safe stock hook.

After proven early tracking, late UI init may query `may_init`; it does not
clear prior activity. Menu arming calls `menu_uvc` synchronously while locked;
the existing adapter enforces its own checks and redraw-on-accept. Every CONNECT
producer calls `observe_connect` before the relevant class or queue path. A true
result permits trying the existing adapter producer; on enqueue/begin failure
call `invalidate`. The consumer uses `claim` only after a proven fresh matching
successful delivery, then uses the existing adapter consumer; failed/unknown
proof, duplicates or visible MSC deny the new path. A failed adapter consumer
must also invalidate the guard and must not dispatch. Both checks and any backend
start must remain inside the externally serialized transaction. Where this cannot
be established, use unsupported/no new UVC path: do not infer Files is safe if a
backend might already be active. This guard never blocks or alters the original
stock Files path, writes flash, supplies callbacks, or adds event IDs.

The real open hooks, serialization boundary, first-session provenance, and
absence of independent MSC/SoftConnect remain production blockers. Run
`py -3 -B test.py` or `python3 -B test.py`; C11 compilation uses `-Werror` and
the binary is placed in a temporary directory.
