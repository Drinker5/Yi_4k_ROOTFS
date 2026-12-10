#!/bin/bash
# Run as root inside WSL2. All absolute camera paths resolve in a disposable chroot.
set -euo pipefail
repo=$(git -C "$(dirname "$0")" rev-parse --show-toplevel)
root=$(mktemp -d)
trap 'rm -rf -- "$root"' EXIT
mkdir -p "$root"/{bin,proc,tmp/SD0,sys/class/udc/controller}
cp /usr/bin/busybox "$root/bin/"
for app in sh awk uname cat gzip sha256sum mkdir mktemp mv rm cp dos2unix chmod; do
    ln -s busybox "$root/bin/$app"
done
git -C "$repo" show v1.10.52:1.10.9/etc/init.d/S99postboot > "$root/stock-start"
card=$root/tmp/SD0
request=$card/yi-usb-inventory.once
report=$request/result/snapshot.txt
start() { PATH=/bin /usr/sbin/chroot "$root" /bin/sh /stock-start; }
mounts() { printf '%s\n' 'c: /tmp/SD0 ambafs rw 0 0' 'tmpfs /tmp tmpfs rw 0 0' > "$root/proc/mounts"; }

mounts
start                          # no card script
cp "$repo/experiments/usb-inventory/bootcmd.sh" "$card/"
start                          # no opt-in
test ! -e "$request"
touch "$request"
start                          # malformed opt-in
test -f "$request"
rm "$request"
mkdir "$request"
echo 'a: /tmp/SD0 ambafs rw 0 0' > "$root/proc/mounts"
start                          # wrong volume
test ! -e "$request/result"
mounts
for name in other .hidden ..hidden; do
    printf 'keep\n' > "$request/$name"
    start
    test ! -e "$request/result"
    grep -Fxq keep "$request/$name"
    mv "$request/$name" "$root/$name"
done
ln -s /absent "$request/.dangling"
start
test ! -e "$request/result"
rm "$request/.dangling"
ln -s /proc "$request/result"
start                          # occupied destination
test ! -e "$root/proc/incomplete.txt"
rm "$request/result"

printf 'CONFIG_USB_GADGET=m\n' | gzip -n > "$root/proc/config.gz"
digest=$(printf 'CONFIG_USB_GADGET=m\n' | sha256sum | cut -d' ' -f1)
printf '%s\n' 'ambarella_udc 10 0 - 0x1234' 'unrelated 10 0 - 0xabcd' > "$root/proc/modules"
echo 'not attached' > "$root/sys/class/udc/controller/state"
# rcS runs stock-start serially. Exercise concurrent calls of the candidate itself.
PATH=/bin /usr/sbin/chroot "$root" /bin/sh /tmp/bootcmd.sh & first=$!
PATH=/bin /usr/sbin/chroot "$root" /bin/sh /tmp/bootcmd.sh & second=$!
wait "$first"
wait "$second"
grep -Fx "config_sha256=$digest" "$report"
grep -Fx 'ambarella_udc' "$report"
grep -Fx 'state=not attached' "$report"
grep -Fx 'snapshot=complete' "$report"
if grep -Eq 'unrelated|0x1234|0xabcd' "$report"; then exit 1; fi
cp "$report" "$root/first-report"
start
cmp "$root/first-report" "$report"
mv "$request/result" "$root/previous"

printf 'broken' > "$root/proc/config.gz"
start                          # read/decompression failure
test ! -e "$report"
test -f "$request/result/incomplete.txt"
test -z "$(find "$root/tmp" -maxdepth 1 -name 'yi-usb-config.*' -print)"
mv "$request/result" "$root/interrupted"
rm "$root/proc/"{config.gz,modules}
rm -r "$root/sys/class/udc/controller"
start                          # optional kernel interfaces absent
grep -Fx 'config_sha256=unavailable' "$report"
grep -Fx 'usb_modules=unavailable' "$report"
grep -Fx 'snapshot=complete' "$report"

mv "$request/result" "$root/last-good"
mv "$root/bin/mv" "$root/bin/mv.off"
start                          # final rename fails; no success filename
test ! -e "$report"
test -f "$request/result/incomplete.txt"
rm "$card/bootcmd.sh"
start                          # disabled on next cold start
test ! -e "$report"
echo 'PASS: isolated stock boot, opt-in, repeat, failure and removal'
