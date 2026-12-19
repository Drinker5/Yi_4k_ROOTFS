# Offline video diagnostics core — proposal, not firmware interface

The proposed SD-root `video-diag.cfg` is not read by this core. Existing
`video_diag=1` + LF remains valid as legacy v1 and selects ALL. New versioned
ASCII configs `video_diag=2:1` + LF and `video_diag=2:2` + LF select lifecycle
(negotiation/start/stop) and ALL respectively. Any other bytes, error, missing
file, oversized input (>32), unknown access or busy access mean OFF.
Reader DATA must return 1..capacity bytes, EOF zero; at most 33 calls. Reader
must not write beyond capacity, and must be bounded and nonblocking.

The C API and record layout changed: no binary or source ABI compatibility is
promised. Schema version 1 is an in-memory model, not a wire format. It records
event, outcome (UNKNOWN/OK/ERROR), caller-supplied sequence and optional
timestamp, and for descriptor-ready only, descriptor type and optional length.
Availability flags distinguish missing from confirmed zero. No clock or I/O is
called by emit. Caller supplies nonzero build/session IDs; uniqueness, timestamp
units, sequence generation, and use of non-sensitive metadata are caller
obligations. No payload, addresses, pointers, credentials or arbitrary values.
Sequence must increase for eligible valid attempts, including dropped attempts;
gaps do not themselves establish loss. Filtered or invalid events do not
consume it. Any malformed input or non-increasing sequence while enabled
latches incomplete, including a rejected descriptor; filtered lifecycle events
do not. OFF ignores inputs. Exactly 16 records, drop-new and saturating loss
count. A loss event itself is metadata about upstream loss.
No synchronization is provided: caller serializes access, asserts READY and
ensures permission while reading, and revokes before any later event on loss.
READY is not proof of mount or ownership.

The pure synthetic classifier separately requires caller assertions of a closed
observation window and complete capture, ALL, zero sink loss and no latched
incompleteness, unknown outcomes or upstream loss event. Neither assertion is
proved by the core. One session object must represent one correlated session;
caller must not mix sessions or alter its internal fields.
Negotiation error, or negotiation OK then start error, selects PRESTART_FAILURE;
negotiation/start/subscription OK in order and no ready descriptor selects
PRODUCER_BUFFERS (a direction for investigation, not proof of cause). After
subscription, at most one successful producer registration and any successful
queue/timeout events are allowed; these events before subscription, duplicates
of required transitions, or anything after failure invalidate the decision.
Any USB event yields UNKNOWN, since there is no per-submit correlation ID;
any descriptor, stop, loss or unknown event also yields UNKNOWN. Missing,
ambiguous, stopped, or incomplete evidence is UNKNOWN. The caller must attest
the observation is complete and unfiltered, and capture every relevant event;
the core cannot prove these premises. USB submit/completion never establishes
host receipt. Events never offered to the core are not automatically detected.

No RTOS worker, safe SD permission/revoke, event hooks, clock/sequence source,
export, host correlation, or firmware integration is established. No changes
to Files or Wi-Fi Live are made.

Offline tests from repository root in WSL (RAM disk):

```
for flags in "" "-DNDEBUG"; do
  cc -std=c11 -Wall -Wextra -Werror -pedantic $flags \
    -fsanitize=address,undefined -g \
    tools/usb-debug/device/video-diag-core.c \
    tools/usb-debug/device/test-video-diag-core.c -o /mnt/z/opencode/test-video-diag-core
  /mnt/z/opencode/test-video-diag-core
done
```

Each prints `PASS video-diag schema, filters, loss, synthetic decisions`.
