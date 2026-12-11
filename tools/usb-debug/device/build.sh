#!/bin/sh
set -eu

if [ "$#" -ne 1 ]; then
    echo "usage: $0 OUTSIDE_REPO_OUTPUT_DIR" >&2
    exit 2
fi
src=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
repo=$(git -C "$src" rev-parse --show-toplevel)
out=$(realpath -m -- "$1")
case "$out/" in
    "$repo/"*) echo "output must be outside the repository" >&2; exit 2 ;;
esac
zig=${ZIG:-zig}
if [ "$("$zig" version)" != "0.13.0" ]; then
    echo "Zig 0.13.0 required (set ZIG to its executable)" >&2
    exit 2
fi
mkdir -p -- "$out"
cd -- "$out"

build() {
    "$zig" cc -target arm-linux.3.10-musleabihf -mcpu=cortex_a9 \
        -std=c99 -O2 -Wall -Wextra -Werror -pedantic -static -s \
        -Wl,--build-id=none "$@"
}
build "$src/camera.c" "$src/gate.c" -o yi-usb-debug-camera-blocked
build "$src/pty.c" "$src/transport.c" "$src/yid1.c" "$src/gate.c" -o yi-usb-debug-pty
