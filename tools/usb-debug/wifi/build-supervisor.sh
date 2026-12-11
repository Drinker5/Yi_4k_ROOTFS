#!/bin/sh
set -eu

if [ "$#" -ne 2 ] || { [ "$1" != arm ] && [ "$1" != native ]; }; then
    echo "usage: [YID_LINK=usb0] $0 arm|native OUTSIDE_REPO_OUTPUT_DIR" >&2
    exit 2
fi

src=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
repo=$(git -C "$src" rev-parse --show-toplevel)
out=$(realpath -m -- "$2")
case "$out/" in
    "$repo/"*) echo "output must be outside the repository" >&2; exit 2 ;;
esac
mkdir -p "$out"
if [ "$1" = arm ]; then
    zig=${ZIG:-zig}
    [ "$("$zig" version)" = 0.13.0 ] || { echo "Zig 0.13.0 required" >&2; exit 2; }
    set -- "$zig" cc -target arm-linux.3.10-musleabihf -mcpu=cortex_a9 -static -s
else
    set -- "${CC:-cc}"
fi
case "${YID_LINK-wlan0}" in
    wlan0) ;;
    usb0) set -- "$@" -DYID_RNDIS ;;
    *) echo "invalid YID_LINK" >&2; exit 2 ;;
esac
"$@" -std=c99 -O2 -Wall -Wextra -Werror -pedantic -Wl,--build-id=none \
    "$src/supervise.c" -o "$out/yi-wifi-supervise"
