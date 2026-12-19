# Offline video diagnostics core — proposal, not firmware interface

Proposed SD-root filename: `video-diag.cfg`. The only enabling content is
exactly the 12 ASCII bytes `video_diag=1` followed by LF (13 bytes total);
everything else, including a missing file, is OFF. Maximum input is 32 bytes.
No actual file is opened here. The reader reports DATA, EOF, ERROR or MISSING;
DATA must produce 1..capacity bytes and EOF must produce zero bytes. Only
complete clean EOF may enable. The bounded reader is called at most 33 times.

The fixed 16-record RAM sink accepts only enumerated event codes and a numeric
value; call sites must use approved metadata only, never payload, credentials,
addresses, or arbitrary data. Full buffer drops new events and increments a
saturating loss count. Nonzero build and session identifiers are required;
the caller supplies them and the core does not establish their uniqueness.
OFF and revoked sessions do not append or increment loss. This is a
single-threaded, caller-serialized core, not a concurrent queue.

Explicit READY is a caller assertion of permission for configuration and session
use, not proof of ownership or merely a mount notification. The caller must
keep that permission valid throughout each read. UNKNOWN,
BUSY, errors, or revocation fail closed. The future adapter must serialize
revocation against event publication, and must do all file I/O outside USB or
other realtime callbacks. The core cannot establish ownership, read the card,
capture events, persist or export logs, or guarantee a callback's latency.
The reader must never write beyond the supplied capacity; reported lengths
are checked but cannot prevent writes by a faulty callback.
Existing Files and Wi-Fi Live paths are not modified.

Offline test commands used from repository root (WSL, output on RAM disk):

```
for flags in "" "-DNDEBUG"; do
  cc -std=c11 -Wall -Wextra -Werror -pedantic $flags \
    -fsanitize=address,undefined -g \
    tools/usb-debug/device/video-diag-core.c \
    tools/usb-debug/device/test-video-diag-core.c -o /mnt/z/opencode/test-video-diag-core
  /mnt/z/opencode/test-video-diag-core
done
```

Expected for each build: `PASS video-diag-core: config, partial/error, gating, overflow, revoke`.
