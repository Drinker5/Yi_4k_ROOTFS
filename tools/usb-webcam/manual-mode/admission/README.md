# First-session admission: source only

No firmware hooks, new messages or IDs, persistent settings, or device access.
Initialize once per normal boot while all participants are offline; reset is not
a detach release. `valid` and GUI `runtime_valid_idle` must be trustworthy
postboot/session/idle facts supplied by the integrator. Only a successful arm
return permits the GUI to display selection; no external ACK is implied.

The GUI and earliest unique CONNECT producer, before class and queue operations,
share one naturally aligned instance in coherent shared RAM. Target C11 32-bit
atomics must be lock-free and ABI-compatible across the actual contexts,
including interrupts. `atomic_is_lock_free` alone does not establish hardware
sharing or DMB/barrier semantics: verify target toolchain, linker, mapping and
inter-context ordering separately. Never copy or access the object non-atomically.

The producer calls `begin` before enqueue. Its CAS publishes the stable choice;
NONE means no enqueue. The sole producer calls `finish` exactly once with the
actual enqueue result. A consumer may claim *before or after* successful finish
because delivery itself must prove enqueue succeeded. A non-NONE claim is
one-shot and is the only permission to dispatch that backend.

**Critical integration prerequisite:** the application must prove the delivered
event is the fresh first CONNECT corresponding to this exact begin, not a stale,
duplicate, unrelated or ambiguous event. This latch cannot establish matching
with stock CONNECT and does not invent an ID or alter its parameters. Pass false
for an unknown/nonmatching delivery: it closes admission. Duplicate claims and
contradictory finish inputs close it too. Enqueue failure closes it. If a
purportedly matched delivery was already claimed and enqueue subsequently reports
failure, the inputs contradict the contract: the latch closes but cannot undo
an already dispatched backend. Preventing that requires proof that delivery
implies enqueue success, not another state transition.

This is neither integration nor evidence for detach, future sessions, controller
behavior or Windows. Offline: `cc -std=c11 -Wall -Wextra -Werror admission.c test-admission.c -o /tmp/test-admission && /tmp/test-admission`.
