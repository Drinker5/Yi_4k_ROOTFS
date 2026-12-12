#!/bin/sh
# Invoked asynchronously by AmbaShell. Only the first invocation may arm RTOS.
set -eu
cd /tmp/fuse_d/yi18
umask 077
mkdir /tmp/yi18-boot || exit 1
case "$1" in
    after)
        [ -f before.txt ] && [ -f request.txt ] && [ ! -e after.txt ] || exit 1
        cat /proc/uptime > after.txt
        exit 0 ;;
    before)
        for f in before.txt after.txt request.txt go wake; do
            [ ! -e "$f" ] || exit 1
        done ;;
    *) exit 1 ;;
esac
cat /proc/uptime > before.txt
i=0
while [ "$i" -lt 90 ]; do
    sleep 1
    i=$((i + 1))
    [ -f request.txt ] || continue
    # Never act on a partial upload. Allow time for PUT completion and logout.
    sleep 3
    digest=$(sha256sum request.txt) || exit 1
    [ "$digest" = "$(cat request.sha)" ] || exit 1
    [ ! -e /tmp/network.active ] && [ ! -e /tmp/rtmp_info.conf ] || exit 1
    [ ! -e ../bootcmd.sh ] && [ ! -e ../firmware.bin ] && [ ! -e ../firmware_force.bin ] || exit 1
    mkdir go
    mkdir wake
    exit 0
done
