#!/bin/sh
# Offline only. Compile the host selector, then expose only read-only inputs
# and a private /dev and /proc to the ARM emulators (Ubuntu 22.04).
set -eu
src=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
parts=$(realpath "${1:?expected v1.10.52 base-parts}")
shift
script=test-rpmsg-pair.py
if [ "${1:-}" = "--cold-start" ]; then
    script=test-cold-start.py
    shift
fi
if [ "$#" -ne 0 ]; then
    echo "usage: $0 base-parts [--cold-start]" >&2
    exit 2
fi
out=$(mktemp -d)
trap 'rm -rf -- "$out"' EXIT

cc -std=c11 -O2 -Wall -Wextra -Werror -pedantic -fPIC -shared -Wl,-z,defs \
    "$src/boot-choice.c" "$src/boot-link.c" "$src/boot-drain.c" \
    "$src/test-rpmsg-pair.c" -o "$out/pair.so"

set -- --unshare-all --die-with-parent --clearenv --ro-bind /usr /usr \
    --symlink usr/lib /lib --symlink usr/lib64 /lib64 --proc /proc --dev /dev \
    --ro-bind "$src" /tests --ro-bind "$out/pair.so" /pair.so \
    --ro-bind "$parts/_part_lnx.a9s" /base-parts/_part_lnx.a9s \
    --ro-bind "$parts/_part_lrtos.a9s" /base-parts/_part_lrtos.a9s
if [ -n "${RPMSG_DEPS:-}" ]; then
    set -- "$@" --ro-bind "$RPMSG_DEPS" /deps --setenv PYTHONPATH /deps
fi
"${BWRAP:-bwrap}" "$@" /usr/bin/python3 -B "/tests/$script" /base-parts /pair.so -v
