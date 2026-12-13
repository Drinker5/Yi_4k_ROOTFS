#!/bin/sh
# Offline only: run identical selector checks natively and as static ARMv7.
set -eu
src=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
out=$(mktemp -d)
trap 'rm -rf -- "$out"' EXIT
cd "$out"
check() {
    set -- -std=c11 -O2 -Wall -Wextra -Werror -pedantic "$src/boot-choice.c" "$@"
    cc "$@" -o test-native
    ./test-native > native.log
    cat native.log
    "${ZIG:-zig}" cc -target arm-linux.3.10-musleabihf -mcpu=cortex_a9 \
        -static -s -Wl,--build-id=none "$@" -o test-arm
    "${QEMU:-qemu-arm-static}" -r 3.10.71 ./test-arm > arm.log
    cmp native.log arm.log
    cat arm.log
}

check "$src/test-boot-choice.c"
check "$src/boot-link.c" "$src/test-boot-frame.c"
check "$src/boot-link.c" "$src/test-boot-link.c"
check "$src/test-card-drain.c"
check "$src/boot-link.c" "$src/boot-drain.c" "$src/test-boot-drain.c"
