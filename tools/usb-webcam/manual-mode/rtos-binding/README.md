# RTOS binding — source-only, unbound

This is a proposed adapter, **not a camera integration or firmware patch**.
The GUI submits a typed request through a supplied queue adapter; the serialized
AppHandler owner calls `binding_owner_request`, then on a fresh CONNECT calls
`binding_owner_connect` before the stock mode-dependent backend selection.
The caller must map its action to a scoped effective mode; it must not write
SetupPref, call a stock setter/save, or start a second backend for NONE.

The transport and event-kind values are configuration, not stock IDs. It must
copy messages, preserve order with CONNECT, never synchronously re-enter the
binding, and report success only for guaranteed enqueue; failure must mean no
delivery. GUI and AppHandler calls must each be serialized on their owner
threads. Readiness is an externally confirmed boot/absent/idle input. Call
connect exactly once for each monotonically increasing, nonzero session.

ACK is emitted only after selection is accepted; failure to enqueue ACK rolls
back the policy while still on the same serialized owner. Only a matching ACK
permits the UI caller to confirm a selection. Failed request enqueue creates no
pending; a rejected request or lost/non-enqueued ACK leaves pending unresolved
and does not authorize a UI update. There is deliberately no timeout reset:
without a proven cancellation/barrier, clearing a pending token could race a
late accepted request. Token wrap is rejected, not reused. The contract that a
successful ACK cannot later be lost must be established, not inferred.
Initialization must occur only with both queues known empty; reinitializing
either side while old requests or ACKs exist can reuse a token. A production
reset/epoch protocol has not been specified.

## First missing stock contract

The previous component fixture intercepts the stock message-post boundary
`0xa01e5da4` into a host list; this does not establish a safe production
message kind, copy/lifetime and failure semantics, consumer dispatch insertion,
or an ACK route back to the GUI thread. Nor is the context and lifetime for a
scoped mode override before `0xa0192554` established. No address here is a
production hook instruction. Do not connect this adapter to firmware until
those contracts, serialization, active-session behavior and recovery are
independently verified.

`test-binding.c` uses a synthetic in-process FIFO and callbacks; it is a
component test only, not a stock queue, camera GUI, ARM runtime or UVC test.
Build and run it outside the repository, for example:

```
gcc -std=c11 -Wall -Wextra -Werror -Itools/usb-webcam/manual-mode \
  tools/usb-webcam/manual-mode/usb-choice.c \
  tools/usb-webcam/manual-mode/manual-mode.c \
  tools/usb-webcam/manual-mode/rtos-binding/binding.c \
  tools/usb-webcam/manual-mode/rtos-binding/test-binding.c \
  -o /path/to/temp/test-binding
```
