#!/bin/sh
# Portable state-machine tests only; no USB/device operations are performed.
set -eu

src=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
tmp=$(mktemp -d "${TMPDIR:-/tmp}/yi-session-mode.XXXXXXXX")
cleanup() {
    status=$?
    trap - EXIT HUP INT TERM
    rm -rf -- "$tmp"
    exit "$status"
}
trap cleanup EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM

cc -std=c99 -O2 -Wall -Wextra -Werror -pedantic \
    "$src/session-mode.c" "$src/test-session-mode.c" \
    -o "$tmp/test-session-mode"
"$tmp/test-session-mode"
cc -std=c99 -O2 -Wall -Wextra -Werror -pedantic \
    "$src/session-fence.c" "$src/test-session-fence.c" \
    -o "$tmp/test-session-fence"
"$tmp/test-session-fence"
