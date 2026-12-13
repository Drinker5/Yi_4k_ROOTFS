# Stock boundary adapter — source only

No platform callbacks or production link are provided. The caller must supply
verified shared-state placement, boot/idle and first-CONNECT provenance, a real
stock enqueue and its exact success predicate, and a synchronous accepted-menu
redraw. `delivery_ok` must establish a fresh unique current-session delivery of
this exact begin, including that delivery implies enqueue success. Unknown,
pending, stale or ambiguous facts must return false. A claim during enqueue is
safe only under that guarantee; contradictory callbacks cannot undo dispatch.

The adapter never persists selection, edits stock state, selects a layout slot,
adds a message or starts a backend. The consumer must dispatch exactly one
backend using only its returned mode, or neither on NONE. A rejected menu
leaves the stock Files default; no redraw occurs. Producer return 1 means an
enqueue was attempted, not that it succeeded: inspect the unmodified RC using
the platform's success predicate. Never fall through to stock dispatch on error.
One instance covers only the first session; no detach/reset semantics are claimed.
The adapter and callbacks must remain valid and safely published across cores.
`placement_ready` must verify actual memory mapping, coherence, ordering,
alignment, cross-core ABI and lock-free atomics, no queued old events, and
exclusive offline boot initialization. The callback contracts are integration
obligations, not facts established by this code.

Run `py -3 test.py` (or `python3 test.py`); requires a C11 `gcc` on PATH.
The executable is built in a temporary directory, never in the repository.
