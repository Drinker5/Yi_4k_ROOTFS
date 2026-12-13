#!/bin/sh
# Synthetic protocol regression only: this does not emulate a USB controller.
set -eu

src=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
tmp=$(CDPATH= cd -- "${TMPDIR:-/tmp}" && pwd -P)
work=
signal_pending=0
cleanup() {
    # Preserve the entry status and prevent a group signal interrupting rm.
    # This runs only in the script process, not in the caller's shell.
    trap '' HUP INT TERM
    trap - EXIT
    if [ -n "$work" ] && ! rm -rf -- "$work"; then
        echo "Could not remove temporary directory: $work" >&2
    fi
    exit "$1"
}
trap 'cleanup "$?"' EXIT
trap '[ "$signal_pending" -ne 0 ] || signal_pending=129' HUP
trap '[ "$signal_pending" -ne 0 ] || signal_pending=130' INT
trap '[ "$signal_pending" -ne 0 ] || signal_pending=143' TERM
# Ignore these signals in mktemp so a group signal cannot prevent it from
# reporting the directory it created; the parent exits after assignment.
work=$(trap '' HUP INT TERM; mktemp -d "$tmp/yi-bulk-uvc.XXXXXXXX")
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM
[ "$signal_pending" -eq 0 ] || exit "$signal_pending"
# This shell and its children only; never change the calling shell's limit.
ulimit -c 0
cd -- "$work"

cc -std=c99 -O2 -Wall -Wextra -Werror -pedantic \
    "$src/test-pattern.c" -o "$work/pattern"
cc -std=c99 -O2 -Wall -Wextra -Werror -pedantic \
    "$src/test-bulk-uvc.c" "$src/bulk-uvc.c" -o "$work/test-bulk"
"$work/pattern" 3 "$work/raw.yuy2"
"$work/test-bulk" "$work/capture.bin"
python3 "$src/check-pattern.py" 3 "$work/raw.yuy2"
python3 "$src/check-bulk-uvc.py" "$work/capture.bin" "$work/raw.yuy2"
printf '%s  %s\n' \
    186705c4b61def96d698b49f4595cfba66704e1f4968e8827c56464db4f1808a \
    "$work/capture.bin" | sha256sum -c
echo "Synthetic regression only; no USB enumeration or reconnect tested."
