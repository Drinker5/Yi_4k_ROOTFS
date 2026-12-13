#!/bin/sh
# Invoked asynchronously by AmbaShell. Only the first invocation may arm RTOS.
set -eu
cd /tmp/fuse_d/yi18
umask 077
clean() {
    # Check via the camera's filesystem, not the filtered network listing.
    listing=$(ls -a1) || exit 1
    for name in $listing; do
        case "$name" in
            .|..|observe.sh|request.sha|before.txt|request.txt) ;;
            *) exit 1 ;;
        esac
    done
    [ ! -e once ] && [ ! -e go ] && [ ! -e wake ] && [ ! -e after.txt ] || exit 1
}
if [ "$1" = prepare ]; then
    clean
    [ ! -e /tmp/yi18-boot ] && [ ! -e before.txt ] && [ ! -e request.txt ] || exit 1
    [ -s request.sha ] && [ -s observe.sh ] || exit 1
    mkdir once
    exit 0
fi
mkdir /tmp/yi18-boot || exit 1
case "$1" in
    after)
        clean
        [ -f before.txt ] && [ -f request.txt ] && [ ! -e after.txt ] || exit 1
        cat /proc/uptime > after.txt
        exit 0 ;;
    before)
        clean
        [ ! -e before.txt ] && [ ! -e request.txt ] || exit 1 ;;
    *) exit 1 ;;
esac
cat /proc/uptime > before.txt
i=0
# Trial 18c: DHCP and host checks delayed the request until about t+62 s.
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
    clean
    mkdir once
    mkdir once/go
    exit 0
done
