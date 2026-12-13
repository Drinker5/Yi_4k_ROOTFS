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
if [ -f /tmp/scenario ]; then
    phy=$(cat /proc/ambarella/usbphy0)
    owner=$(cat /tmp/owner)
    echo "$name $* | phy=$phy owner=$owner" >> /tmp/events
    if [ "$name $*" = 'modprobe ambarella_udc' ] && [ "$owner" = busy ]; then
        echo 'UDC rejected by test double' >> /tmp/events
        exit 1
    fi
    fail=$(cat /tmp/fail)
    if [ "$name $*" = "$fail" ]; then
        echo "injected failure: $name $*" >> /tmp/events
        exit 1
    fi
    case "$name $*" in
        'modprobe ambarella_udc') echo loaded > /tmp/udc ;;
        'rmmod ambarella_udc') echo absent > /tmp/udc ;;
        'modprobe g_ether') echo loaded > /tmp/gadget ;;
        'rmmod g_ether') echo absent > /tmp/gadget ;;
    esac
    exit 0
fi
fail=$(cat /tmp/fail)
if [ "$name $*" = "$fail" ] || { [ "$fail" = 'modprobe g_ether' ] && [ "$name" = ifconfig ]; }; then
    echo "failed $name $*" >> /tmp/trace
    exit 1
fi
echo "$name $*" >> /tmp/trace
SH
chmod +x "$root/bin/mock"
for name in uname modprobe rmmod ifconfig dnsmasq udhcpc ps sleep; do ln -s mock "$root/bin/$name"; done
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

# The owner and module files below are *test-double state*, not RTOS or kernel
# observations. The real scripts are never given an ownership API. Log PHY
# at each intercepted command to check ordering of the stock shell operations.
scenario() {
    : > "$root/tmp/scenario"
    : > "$root/tmp/events"
    echo "$1" > "$root/tmp/owner"
    echo absent > "$root/tmp/udc"
    echo absent > "$root/tmp/gadget"
    echo host > "$phy"
}
events="$root/tmp/events"
state() { grep -qx "$2" "$root/tmp/$1"; }

scenario busy
run '' usb_ether.sh start > "$root/output"
grep -qx 'modprobe usb-common | phy=device owner=busy' "$events"
[[ $(head -n 1 "$events") = 'modprobe usb-common | phy=device owner=busy' ]]
grep -qx 'modprobe ambarella_udc | phy=device owner=busy' "$events"
grep -qx 'UDC rejected by test double' "$events"
grep -qx 'modprobe g_ether | phy=device owner=busy' "$events"
[[ $(grep -n '^UDC rejected' "$events" | cut -d: -f1) -lt $(grep -n '^modprobe g_ether ' "$events" | cut -d: -f1) ]]
[[ $(grep -c '^sleep 1 |' "$events") = 11 ]]
state udc absent
state gadget loaded
grep -qx device "$phy"
grep -qx 'Connect ip fail for usb0' "$root/output"
echo 'PASS: busy double rejects UDC; stock start continues after PHY write'

scenario unknown
run '' usb_ether.sh start > "$root/output"
grep -qx 'modprobe ambarella_udc | phy=device owner=unknown' "$events"
state udc loaded
state gadget loaded
grep -qx device "$phy"
echo 'PASS: unknown owner does not stop stock start in the double'

scenario free
run '' usb_ether.sh start > "$root/output"
: > "$events"
run '' usb_ether.sh start > "$root/output"
grep -qx 'modprobe ambarella_udc | phy=device owner=free' "$events"
grep -qx 'modprobe g_ether | phy=device owner=free' "$events"
state udc loaded
state gadget loaded
echo 'PASS: repeated start repeats module requests in the permissive double'

scenario free
rm "$root/tmp/wifi.conf"
run '' usb_ether.sh start > "$root/output" 2> "$root/errors"
grep -q 'wifi.conf' "$root/errors"
grep -qx 'udhcpc -i usb0 -A 1 -b -x hostname: | phy=device owner=free' "$events"
state udc loaded
state gadget loaded
grep -qx device "$phy"
echo 'ETHER_IP=192.168.100.1' > "$root/tmp/wifi.conf"
echo 'PASS: missing configuration falls through to modeled DHCP'

# This check belongs to the test, not the product. Change the simulated
# owner after the check and before launching the unmodified stock script.
scenario free
state owner free
echo busy > "$root/tmp/owner"
run '' usb_ether.sh start > "$root/output"
grep -qx 'modprobe ambarella_udc | phy=device owner=busy' "$events"
grep -qx 'UDC rejected by test double' "$events"
state udc absent
state gadget loaded
grep -qx device "$phy"
echo 'PASS: simulated connect after external check is not detected by stock start'

# Fail g_ether after a successful UDC load, then execute both stock stop
# targets. Capture separate traces: usb_ether stop does not unload UDC;
# owner 0 attempts it but can hide its failure behind later rmmod calls.
scenario free
run 'modprobe g_ether' usb_ether.sh start > "$root/output"
state udc loaded
state gadget absent
grep -qx device "$phy"
: > "$events"
run '' usb_ether.sh stop > "$root/output" 2> "$root/errors"
[[ $(grep -c 'you need to specify whom to kill' "$root/errors") = 2 ]]
grep -qx 'rmmod g_ether | phy=device owner=free' "$events"
if grep -q 'rmmod ambarella_udc' "$events"; then exit 1; fi
state udc loaded
state gadget absent
grep -qx device "$phy"
: > "$events"
run 'rmmod ambarella_udc' remove_usb_modules.sh > "$root/output"
grep -qx 'injected failure: rmmod ambarella_udc' "$events"
grep -qx 'rmmod usb-common | phy=device owner=free' "$events"
state udc loaded
grep -qx device "$phy"
echo 'PASS: stock stops leave device PHY and failed UDC unload masked'

: > "$events"
run '' remove_usb_modules.sh > "$root/output"
grep -qx 'rmmod ambarella_udc | phy=device owner=free' "$events"
state udc absent
grep -qx device "$phy"
echo 'PASS: successful retry removes modeled UDC but does not restore PHY'
