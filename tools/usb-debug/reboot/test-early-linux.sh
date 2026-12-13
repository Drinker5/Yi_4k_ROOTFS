#!/bin/bash
# Stock controls and card-hold experiments in an isolated ARM userspace.
# Usage: sudo bash test-early-linux.sh EXTRACTED_ROOTFS
set -euo pipefail
base=$(realpath "${1:?expected extracted v1.10.52 rootfs}")
if [[ ${2-} != private ]]; then
    exec unshare --mount --net --pid --fork --mount-proc --propagation private \
        bash "$0" "$base" private
fi
[[ $$ == 1 && $base != / ]]
root=$(mktemp -d)
trap 'rm -rf -- "$root"' EXIT

# Fail closed on any mismatch in inputs actually executed or loaded.
verify_base() (
    cd "$base"
    sha256sum -c <<'HASHES'
8e1e2f7ca7653830e804312fcb482ee2e98eaee3c2e9bf57dc0403054dfdece2  bin/busybox
97ccc5ef80687403eb028d42459fe5fba376fb83fde11e79589059bd6c30284e  lib/ld-linux-armhf.so.3
0db7dce07f804c42c7e0d8c60cfb72193eb45331214d0ffd772a7d2ffa5090fc  lib/libc.so.6
3d7e75e692c60b66fea714d8b62d31f9810b4ad3d8d968691dc5d396790f295c  lib/libm.so.6
3d33aac34bc84006a05789f6fcbe6dc745ed89b210aafc54671e82a25d8a6c2c  lib/libpthread.so.0
77798c5ae4305097bdf4685097a744ea6630e5335187eb0abaa162ebb28749e7  lib/libnsl.so.1
7865244d22219839e291f3bb04d9bd23f116409ebcadd1476d66c483eeb21d9d  lib/librt.so.1
89202e36062f80e09b4ba852d89a388642039dde7d1727506e155311d696d8e9  lib/libutil.so.1
04939e0567f5a8b0d6a8f56c6b4dc1814323cf5908d6b5c041229590f11e7a79  usr/lib/libtirpc.so.1
78c40f54f0dc04a6c17706c495ddc9053d9ad408af7d01838affcbbf38b1d280  etc/init.d/rcS
0dd298cfc873e34b7aab99903e9777ee35ec8607c45cbbfb6a1d989ebc6d661f  etc/init.d/S50service
dfc871d76df58714162e4011304ca07d11d18a1a585b9a30c71111c81ffde2f7  etc/init.d/S60postservice
cf70f7debfb695016ae424931d98fada4b33e6dec24f5363d29d6542b7c259d5  etc/init.d/S99bootdone
a434d3d726a54650927684fc818d052f89c479fe0970fade7c028892eeb2851e  etc/init.d/S99postboot
54318b3b84679e690d261bb2e567ac0518b1cecb2655eda4248e95f4e82895f2  usr/local/share/script/ambernation.sh
64764dc20f08a04a502713fad7ebd7590ece5aa7172e8fa57f6443d4bf87fd1b  usr/local/share/script/sd_script.sh
HASHES
)
verify_base
mkdir -p "$root"/{bin,lib,etc/init.d,etc/ppp,usr/bin,usr/lib,usr/local/share/script,tmp/SD0,model,dev,proc/sys/vm,sys/power,var/www}
cp -L "$base/bin/busybox" "$root/bin/"
cp -L "$base"/lib/{ld-linux-armhf.so.3,libc.so.6,libm.so.6,libpthread.so.0,libnsl.so.1,librt.so.1,libutil.so.1} "$root/lib/"
cp -L "$base/usr/lib/libtirpc.so.1" "$root/usr/lib/"
cp "$base"/etc/init.d/{rcS,S50service,S60postservice,S99bootdone,S99postboot} "$root/etc/init.d/"
cp "$base/usr/local/share/script/ambernation.sh" "$root/etc/init.d/S51hibernation"
for app in sh mkdir ln uname grep chmod dos2unix; do ln -s busybox "$root/bin/$app"; done
: > "$root/dev/null"
printf '#!/bin/sh\n:\n' > "$root/usr/local/share/script/sync_rtc.sh"
printf '#!/bin/sh\nexit 0\n' > "$root/usr/local/share/script/chip.detecting.sh"
cat > "$root/bin/insmod" <<'SH'
#!/bin/sh
echo insmod:mock >> /model/trace
exit 1
SH
cat > "$root/bin/mount" <<'SH'
#!/bin/sh
if [ "$#" = 0 ]; then
    echo mount:list >> /model/trace
    if [ -f /model/lose-live-on-list ]; then
        /bin/busybox rm -f /model/card-live /model/lose-live-on-list
        echo live:lost:model >> /model/trace
    fi
    [ ! -f /model/mounted ] || echo 'c: on /tmp/SD0 type ambafs (rw)'
    exit 0
fi
if [ -f /model/audit ]; then
    case "$1:$2" in
        -t:ambafs) echo "ambafs:$3:$4" >> /model/trace ;;
        --bind:*) echo "bind:$2:$3" >> /model/trace ;;
        *) echo "mount:other:$*" >> /model/trace ;;
    esac
fi
if [ "$2" = ambafs ] && [ "$3" = c: ]; then
    echo mount:SD0 >> /model/trace
    [ "$CONNECT" != early ] || echo CONNECT:model >> /model/trace
    case "$CARD" in
        absent) echo mount:no-media >> /model/trace; echo 'mount: no media' >&2; exit 1 ;;
        fail) echo mount:error >> /model/trace; echo 'mount: simulated I/O error' >&2; exit 1 ;;
        *) echo mount:ok >> /model/trace; : > /model/mounted ;;
    esac
    if [ "$CARD" = now ]; then /bin/busybox cp /model/card-boot /tmp/SD0/bootcmd.sh; fi
fi
exit 0
SH
cat > "$root/bin/cp" <<'SH'
#!/bin/sh
if [ "$COPYFAIL" = yes ] && [ "$1" = /tmp/SD0/bootcmd.sh ] && [ "$2" = /tmp/ ]; then
    echo cp:failed >> /model/trace
    echo 'cp: simulated failure before opening destination' >&2
    exit 1
fi
exec /bin/busybox cp "$@"
SH
cat > "$root/bin/sleep" <<'SH'
#!/bin/sh
echo hibernate:sleep >> /model/trace
if [ "$STALL" = yes ]; then exec /bin/busybox sleep 30; fi
SH
printf '#!/bin/sh\n:\n' > "$root/bin/sync"
cat > "$root/usr/bin/remoteapi_disc_daemon" <<'SH'
#!/bin/sh
echo postservice >> /model/trace
if [ "$CARD" = late ]; then cp /model/card-boot /tmp/SD0/bootcmd.sh; fi
SH
cat > "$root/usr/bin/SendToRTOS" <<'SH'
#!/bin/sh
echo boot_done:mock >> /model/trace
SH
cat > "$root/model/card-boot" <<'SH'
echo bootcmd:entered >> /model/trace
[ "$CONNECT" != late ] || echo CONNECT:model >> /model/trace
SH
cat > "$root/model/old-boot" <<'SH'
echo bootcmd:old >> /model/trace
SH
chmod +x "$root"/bin/{insmod,mount,cp,sleep,sync} "$root/usr/bin/"* "$root/usr/local/share/script/chip.detecting.sh"

run() {
    local card=$1 connect=$2 stall=$3 expected=$4 restore=${5-no} copyfail=${6-no} rc=0 limit=15s
    rm -f "$root/model/trace" "$root/model/mounted" "$root/tmp/SD0/bootcmd.sh" "$root/tmp/bootcmd.sh"
    if [[ $restore == yes ]]; then cp "$root/model/old-boot" "$root/tmp/bootcmd.sh"; fi
    if [[ $stall == yes ]]; then limit=2s; fi
    timeout "$limit" env -i PATH=/bin:/usr/bin QEMU_SET_ENV=LD_LIBRARY_PATH=/lib:/usr/lib CARD="$card" CONNECT="$connect" STALL="$stall" COPYFAIL="$copyfail" \
        /usr/sbin/chroot "$root" /bin/sh /etc/init.d/rcS > "$root/model/output" 2>&1 || rc=$?
    [[ $rc == "$expected" ]] || { cat "$root/model/output"; echo "unexpected rc=$rc"; exit 1; }
    echo "CASE $card/$connect/$stall rc=$rc"
    cat "$root/model/trace"
    cat "$root/model/output"
}
expect() {
    local actual
    actual=$(cat "$root/model/trace")
    [[ $actual == "$1" ]] || { printf 'expected trace:\n%s\nactual trace:\n%s\n' "$1" "$actual"; exit 1; }
}
prefix=$'insmod:mock\nmount:SD0'
tail=$'hibernate:sleep\npostservice\nboot_done:mock'
mounted=$'mount:ok\nmount:list'
no_media=$'mount:no-media\nmount:list'
error=$'mount:error\nmount:list'
diag() {
    grep -Fq -- "$1" "$root/model/output" || { cat "$root/model/output"; echo "missing diagnostic: $1"; exit 1; }
}
run nomod early no 0
expect "$prefix"$'\nCONNECT:model\n'"$mounted"$'\n'"$tail"
diag 'sh: on: unknown operand'
[[ -f $root/model/mounted && ! -e $root/tmp/bootcmd.sh ]]
run absent early no 0
expect "$prefix"$'\nCONNECT:model\n'"$no_media"$'\n'"$tail"
diag 'mount: no media'
diag 'sh: 0: unknown operand'
[[ ! -e $root/model/mounted && ! -e $root/tmp/bootcmd.sh ]]
run fail early no 0
expect "$prefix"$'\nCONNECT:model\n'"$error"$'\n'"$tail"
diag 'mount: simulated I/O error'
diag 'sh: 0: unknown operand'
[[ ! -e $root/model/mounted && ! -e $root/tmp/bootcmd.sh ]]
run late early no 0
expect "$prefix"$'\nCONNECT:model\n'"$mounted"$'\n'"$tail"$'\nbootcmd:entered'
diag 'sh: on: unknown operand'
[[ -f $root/tmp/bootcmd.sh ]]
run now late no 0
expect "$prefix"$'\n'"$mounted"$'\n'"$tail"$'\nbootcmd:entered\nCONNECT:model'
run now early yes 124
expect "$prefix"$'\nCONNECT:model\n'"$mounted"$'\nhibernate:sleep'
[[ ! -e $root/tmp/bootcmd.sh ]]

# Observe for one second after rcS exits; this is not proof about omitted daemons.
run absent early no 0
cp "$root/model/card-boot" "$root/tmp/SD0/bootcmd.sh"
sleep 1
expect "$prefix"$'\nCONNECT:model\n'"$no_media"$'\n'"$tail"
[[ ! -e $root/tmp/bootcmd.sh ]]
# A deliberately invoked second rcS, not an automatic retry, does pick it up.
timeout 15s env -i PATH=/bin:/usr/bin QEMU_SET_ENV=LD_LIBRARY_PATH=/lib:/usr/lib CARD=nomod CONNECT=early STALL=no COPYFAIL=no \
    /usr/sbin/chroot "$root" /bin/sh /etc/init.d/rcS > "$root/model/output" 2>&1
expect "$prefix"$'\nCONNECT:model\n'"$no_media"$'\n'"$tail"$'\n'"$prefix"$'\nCONNECT:model\n'"$mounted"$'\n'"$tail"$'\nbootcmd:entered'
[[ -e $root/tmp/bootcmd.sh ]]

# Model restored /tmp containing old bytes. The copy fails before opening its
# destination; S99postboot nevertheless continues and executes those bytes.
run now late no 0 yes yes
expect "$prefix"$'\n'"$mounted"$'\n'"$tail"$'\ncp:failed\nbootcmd:old'
diag 'cp: simulated failure before opening destination'
cmp "$root/model/old-boot" "$root/tmp/bootcmd.sh"
cmp "$root/model/card-boot" "$root/tmp/SD0/bootcmd.sh"
run nomod late no 0 yes yes
expect "$prefix"$'\n'"$mounted"$'\n'"$tail"
cmp "$root/model/old-boot" "$root/tmp/bootcmd.sh"
[[ ! -e $root/tmp/SD0/bootcmd.sh ]]
echo 'PASS: 9 isolated scenarios and explicit second rcS'

# 19з: does a failed early decision or a hold before S50 prevent card requests?
# Only the chroot is modified. Record attempted mounts, not their kernel outcome.
init="$root/etc/init.d"
cp "$base/usr/local/share/script/sd_script.sh" "$root/usr/local/share/script/"
touch "$root/model/audit"
rm "$init/S51hibernation"
cat > "$init/S49decision" <<'SH'
#!/bin/sh
echo decision:unavailable >> /model/trace
exit 1
SH
chmod +x "$init/S49decision"
run nomod late no 0
stock_binds=$'bind:/tmp/SD0:/tmp/fuse_d\nbind:/tmp/DCIM:/var/www/DCIM'
stock_debugfs='mount:other:-t debugfs none /sys/kernel/debug/'
expect $'decision:unavailable\ninsmod:mock\nambafs:a::/tmp/FL0\nambafs:c::/tmp/SD0\nmount:SD0\nmount:ok\nambafs:c:/dcim:/tmp/DCIM\n'"$stock_binds"$'\n'"$stock_debugfs"$'\nmount:list\npostservice\nboot_done:mock'

# Suppress just the card mounts. Inject a pending insertion as soon as the
# stock S50 script starts util_svc. Its real scheduling is unknown.
sed -i '/^mount -t ambafs c:/d; /^mount --bind /d' "$init/S50service"
cat > "$root/usr/bin/ipcbind" <<'SH'
#!/bin/sh
echo ipcbind:mock >> /model/trace
SH
cat > "$root/usr/bin/util_svc" <<'SH'
#!/bin/sh
echo util:insert >> /model/trace
exec /bin/sh /usr/local/share/script/sd_script.sh mount /tmp/SD0 c: ambafs
SH
chmod +x "$root/usr/bin/"{ipcbind,util_svc}
attempt=$'mount:list\nambafs:c::/tmp/SD0\nmount:SD0'
run nomod late no 0
expect $'decision:unavailable\ninsmod:mock\nambafs:a::/tmp/FL0\nipcbind:mock\nutil:insert\n'"$attempt"$'\nmount:ok\n'"$stock_debugfs"$'\nmount:list\npostservice\nboot_done:mock'
cp "$base/etc/init.d/S50service" "$init/"

# Stop this rcS invocation at the boundary, before insmod or util_svc.
sed -i '/^for i in /a\     [ "$i" != /etc/init.d/S50service ] || exit 1' "$init/rcS"
run nomod late no 1
expect 'decision:unavailable'
[[ ! -e $root/model/mounted ]]

# Inject the independent Util callback explicitly; no daemon is running here.
hot_insert() {
    timeout 15s env -i PATH=/bin:/usr/bin QEMU_SET_ENV=LD_LIBRARY_PATH=/lib:/usr/lib \
        CARD="$1" /usr/sbin/chroot "$root" /bin/sh /usr/local/share/script/sd_script.sh \
        mount /tmp/SD0 c: ambafs
}
hot_insert fail
expect $'decision:unavailable\n'"$attempt"$'\nmount:error'
[[ ! -e $root/model/mounted ]]
hot_insert nomod
hot_insert nomod
expect $'decision:unavailable\n'"$attempt"$'\nmount:error\n'"$attempt"$'\nmount:ok\nmount:list'
[[ -f $root/model/mounted ]]
echo 'PASS: failed S49, S50 without card mounts, pre-S50 hold, hot insert (failure, retry, duplicate)'

source "$(dirname -- "${BASH_SOURCE[0]}")/test-card-hold-linux.sh"
source "$(dirname -- "${BASH_SOURCE[0]}")/test-card-admission-linux.sh"
verify_base >/dev/null
echo 'PASS: source inputs unchanged (15 SHA-256)'
