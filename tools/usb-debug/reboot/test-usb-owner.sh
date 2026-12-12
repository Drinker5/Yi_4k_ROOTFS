#!/bin/bash
# Run the stock RPC targets under ARM binfmt in a disposable, device-free root.
set -euo pipefail
base=$(realpath "$1")
[[ $base != / && -x $base/bin/busybox ]]
if [[ ${2-} != private ]]; then
    exec unshare --mount --net --pid --fork --mount-proc --propagation private \
        bash "$0" "$base" private
fi
[[ $$ == 1 ]]
root=$(mktemp -d)
trap 'rm -rf -- "$root"' EXIT
scripts=usr/local/share/script
modules=lib/modules/3.10.71/kernel
mkdir -p "$root"/{bin,lib,usr/lib,proc/ambarella,tmp} "$root/$scripts"
cp -L "$base/bin/busybox" "$root/bin/"
cp -L "$base"/lib/{ld-linux-armhf.so.3,libc.so.6,libm.so.6,libpthread.so.0,libnsl.so.1} "$root/lib/"
cp -L "$base/usr/lib/libtirpc.so.1" "$root/usr/lib/"
cp "$base/$scripts"/{insert_usb_modules.sh,remove_usb_modules.sh,usb_ether.sh} "$root/$scripts/"
(
    cd "$root"
    sha256sum --check --quiet <<'HASH'
8e1e2f7ca7653830e804312fcb482ee2e98eaee3c2e9bf57dc0403054dfdece2  bin/busybox
292f82813a5c65ff5f87557d674c7328806b5999709f955758bbe3fa16e8574e  usr/local/share/script/insert_usb_modules.sh
ff61fa2feaa430708778f41a0f57d64679e78925b5d6fd444e34a70613d04769  usr/local/share/script/remove_usb_modules.sh
5a2d9a3b135825965ab78169a3bd3df3a4378986dd5c3e5d1acf5698adedd25c  usr/local/share/script/usb_ether.sh
HASH
)
# Match the release's file-presence checks without copying a single module.
for path in "$base/$modules"/{drivers/usb/{,core/,host/,gadget/}*.ko,fs/configfs/configfs.ko}; do
    [[ -f $path ]] || continue
    file="$root/${path#"$base/"}"
    mkdir -p "$(dirname "$file")"
    touch "$file"
done
for name in sh grep cat tr cut; do ln -s busybox "$root/bin/$name"; done
cat > "$root/bin/mock" <<'SH'
#!/bin/sh
name=${0##*/}
if [ "$name" = uname ]; then echo 3.10.71; exit 0; fi
fail=$(cat /tmp/fail)
if [ "$name $*" = "$fail" ] || { [ "$fail" = 'modprobe g_ether' ] && [ "$name" = ifconfig ]; }; then
    echo "failed $name $*" >> /tmp/trace
    exit 1
fi
echo "$name $*" >> /tmp/trace
SH
chmod +x "$root/bin/mock"
for name in uname modprobe rmmod ifconfig dnsmasq ps sleep; do ln -s mock "$root/bin/$name"; done
trace="$root/tmp/trace"
phy="$root/proc/ambarella/usbphy0"
echo 'ETHER_IP=192.168.100.1' > "$root/tmp/wifi.conf"
run() {
    echo "$1" > "$root/tmp/fail"
    : > "$trace"
    shift
    env -i PATH=/bin QEMU_SET_ENV=LD_LIBRARY_PATH=/lib:/usr/lib \
        /usr/sbin/chroot "$root" /bin/sh "/$scripts/$1" "${@:2}"
}

run '' insert_usb_modules.sh start
grep -qx 'modprobe ambarella_udc' "$trace"
grep -qx 'modprobe libcomposite' "$trace"
[[ ! -e $phy ]]
if grep -Eq 'g_ether|usb0' "$trace"; then exit 1; fi
echo 'PASS: owner 1 target loads UDC without starting Ethernet'

run 'modprobe ambarella_udc' insert_usb_modules.sh start
grep -qx 'failed modprobe ambarella_udc' "$trace"
grep -qx 'modprobe libcomposite' "$trace"
echo 'PASS: later module success masks UDC load failure'

run 'rmmod ambarella_udc' remove_usb_modules.sh
grep -qx 'failed rmmod ambarella_udc' "$trace"
grep -qx 'rmmod usb-common' "$trace"
if grep -q 'g_ether' "$trace"; then exit 1; fi
echo 'PASS: owner 0 target skips g_ether and can mask UDC unload failure'

echo host > "$phy"
run 'modprobe g_ether' usb_ether.sh start > "$root/output"
grep -qx 'failed modprobe g_ether' "$trace"
grep -qx 'failed ifconfig usb0 up' "$trace"
grep -qx 'Connect ip fail for usb0' "$root/output"
grep -qx device "$phy"
if run 'rmmod g_ether' usb_ether.sh stop >> "$root/output" 2>"$root/errors"; then
    echo 'expected failed removal of absent g_ether' >&2
    exit 1
fi
grep -qx 'failed rmmod g_ether' "$trace"
if grep -q 'ambarella_udc' "$trace"; then exit 1; fi
grep -qx device "$phy"
echo 'PASS: Ethernet stop after failed start leaves PHY in device mode and skips UDC'
