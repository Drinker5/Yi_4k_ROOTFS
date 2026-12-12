#!/bin/bash
# Run in an isolated mount namespace on the extracted v1.10.52 rootfs.
set -euo pipefail
root=$(realpath "$1")
trial=$(realpath "$2")
[[ $root != / && -x $root/bin/busybox && -f $trial/card/yi18/observe.sh ]]
if [[ ${3-} != private ]]; then
    exec unshare --mount --net --pid --fork --mount-proc --propagation private \
        bash "$0" "$root" "$trial" private
fi
[[ $(readlink /proc/self/ns/mnt) != "$(readlink /proc/1/ns/mnt)" || $$ == 1 ]]
mount -t tmpfs -o size=8m tmpfs "$root/tmp"
mount -t tmpfs -o size=1m tmpfs "$root/dev"
mount -t tmpfs -o size=1m tmpfs "$root/proc"
touch "$root/dev/null"
echo '12.34 10.01' > "$root/proc/uptime"
mkdir "$root/tmp/fuse_d"
cd "$root/tmp/fuse_d"
run() { chroot "$root" /bin/sh /tmp/fuse_d/yi18/observe.sh "$1"; }
for test in cycle partial live bootcmd stale; do
    cp -r "$trial/card/yi18" .
    if [[ $test == stale ]]; then cp "$trial/ticket" yi18/request.txt; fi
    run before &
    pid=$!
    if [[ $test != stale ]]; then
        for i in {1..100}; do
            [[ -s yi18/before.txt ]] && break
            sleep .05
        done
        cmp yi18/before.txt "$root/proc/uptime"
        case "$test" in
            live) touch ../network.active ;;
            bootcmd) touch bootcmd.sh ;;
        esac
        if [[ $test == partial ]]; then
            head -c 3 "$trial/ticket" > yi18/request.txt
        else
            cp "$trial/ticket" yi18/request.txt
        fi
    fi
    result=0
    wait "$pid" || result=$?
    if [[ $test == cycle ]]; then
        [[ $result == 0 && -d yi18/go && -d yi18/wake ]]
        rmdir yi18/go yi18/wake
        if run after; then exit 1; fi
        [[ ! -e yi18/after.txt ]]
        rmdir ../yi18-boot
        echo '10.05 8.00' > "$root/proc/uptime"
        run after
        cmp yi18/after.txt "$root/proc/uptime"
    else
        [[ $result != 0 && ! -e yi18/go && ! -e yi18/wake ]]
    fi
    echo "PASS: $test (before exit=$result)"
    rm -rf yi18 ../yi18-boot ../network.active bootcmd.sh
done
