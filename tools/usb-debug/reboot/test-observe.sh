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
for test in cycle partial live bootcmd stale once go wake late missing-hash dhcp-delay; do
    cp -r "$trial/card/yi18" .
    case "$test" in
        once|go|wake) mkdir "yi18/$test" ;;
        missing-hash) rm yi18/request.sha ;;
    esac
    if [[ $test == stale ]]; then cp "$trial/ticket" yi18/request.txt; fi
    if [[ $test =~ ^(stale|once|go|wake|missing-hash)$ ]]; then
        if run prepare; then exit 1; fi
        [[ ! -e yi18/before.txt && ! -e yi18/once/go ]]
        if [[ $test == missing-hash ]]; then
            [[ ! -e yi18/once ]]
            echo 'PASS: missing-hash, preparation refused'
            rm -rf yi18
            continue
        fi
    else
        run prepare
        [[ -d yi18/once ]]
        if run prepare; then exit 1; fi
        rmdir yi18/once
    fi
    run before &
    pid=$!
    if [[ ! $test =~ ^(stale|once|go|wake)$ ]]; then
        for i in {1..100}; do
            [[ -s yi18/before.txt ]] && break
            sleep .05
        done
        cmp yi18/before.txt "$root/proc/uptime"
        case "$test" in
            live) touch ../network.active ;;
            bootcmd) touch bootcmd.sh ;;
            late) mkdir yi18/once ;;
            dhcp-delay) sleep 62 ;; # Observed before.txt -> request.txt on the camera
        esac
        if [[ $test == partial ]]; then
            head -c 3 "$trial/ticket" > yi18/request.txt
        else
            cp "$trial/ticket" yi18/request.txt
        fi
    fi
    result=0
    wait "$pid" || result=$?
    if [[ $test == dhcp-delay ]]; then
        [[ $result == 0 && -d yi18/once/go && ! -e yi18/after.txt ]]
    elif [[ $test == cycle ]]; then
        [[ $result == 0 && -d yi18/once/go ]]
        # Replay persisted directory prefixes of the real successful run.
        # First entry removes an empty "once"; a non-empty one selects after.
        for cut in parent child consumed; do
            cp -r yi18 ../saved
            mv ../yi18-boot ../old-boot
            case "$cut" in
                parent) rmdir yi18/once/go yi18/once; mode=before ;;
                child) mode=after ;;
                consumed) rmdir yi18/once/go yi18/once; mode=after ;;
            esac
            if run prepare; then exit 1; fi
            if run "$mode"; then
                [[ $cut == consumed && -s yi18/after.txt ]]
            else
                [[ $cut != consumed ]]
            fi
            if [[ $cut != child ]]; then [[ ! -e yi18/once ]]; fi
            rm -rf yi18 ../yi18-boot
            mv ../saved yi18
            mv ../old-boot ../yi18-boot
            echo "PASS: restart at $cut, no fresh signal"
        done
        rmdir yi18/once/go yi18/once
        if run after; then exit 1; fi
        [[ ! -e yi18/after.txt ]]
        rmdir ../yi18-boot
        echo '10.05 8.00' > "$root/proc/uptime"
        run after
        cmp yi18/after.txt "$root/proc/uptime"
    else
        [[ $result != 0 && ! -e yi18/once/go ]]
        if [[ $test =~ ^(stale|once|go|wake)$ ]]; then
            [[ ! -e yi18/before.txt ]]
        fi
    fi
    echo "PASS: $test (before exit=$result)"
    rm -rf yi18 ../yi18-boot ../network.active bootcmd.sh
done
