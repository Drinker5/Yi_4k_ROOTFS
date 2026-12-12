#!/bin/bash
# Exercise stock startup decisions under ARM binfmt. No camera, devices or real modules.
set -euo pipefail
base=$(realpath "$1")
[[ $base != / && -x $base/bin/busybox && -f $base/etc/init.d/S99postboot ]]
if [[ ${2-} != private ]]; then
    exec unshare --mount --net --pid --fork --mount-proc --propagation private \
        bash "$0" "$base" private
fi
[[ $$ == 1 ]]
root=$(mktemp -d)
trap 'rm -rf -- "$root"' EXIT
scripts=usr/local/share/script
module=lib/modules/3.10.71/kernel/drivers/usb/gadget/g_ether.ko
mkdir -p "$root"/{bin,usr/bin,usr/lib,etc/init.d,proc/ambarella,tmp/SD0} "$root/$scripts"
mkdir -p "$root/$(dirname "$module")"
cp -L "$base/bin/busybox" "$root/bin/"
cp -L "$base"/lib/{ld-linux-armhf.so.3,libc.so.6,libm.so.6,libpthread.so.0,libnsl.so.1} "$root/lib/"
cp -L "$base/usr/lib/libtirpc.so.1" "$root/usr/lib/"
for app in sh grep cat sed dos2unix cp chmod; do
    ln -s busybox "$root/bin/$app"
done
cp "$base/etc/init.d/S99postboot" "$root/etc/init.d/"
cp "$base/$scripts"/{wifi.conf,wifi_start.sh,usb_ether.sh,insert_usb_modules.sh} "$root/$scripts/"
[[ -r $base/$module ]]
touch "$root/$module"   # Only the file-existence test is relevant.
cat > "$root/bin/mock" <<'SH'
#!/bin/sh
echo "${0##*/} $*" >> /tmp/trace
case "${0##*/}" in
    uname) echo 3.10.71 ;;
    modprobe) [ ! -e /tmp/module-failure ] ;;
    ifconfig)
        [ ! -e /tmp/module-failure ] || exit 1
        if [ "$#" = 1 ]; then echo 'inet addr:192.168.100.1'; fi ;;
esac
SH
chmod +x "$root/bin/mock"
for name in uname modprobe ifconfig dnsmasq udhcpc sleep; do
    ln -s mock "$root/bin/$name"
done
ln -s /bin/mock "$root/usr/bin/SendToRTOS"
ln -s /bin/mock "$root/$scripts/t_gpio.sh"
run() { env -i PATH=/bin:/usr/bin QEMU_SET_ENV=LD_LIBRARY_PATH=/lib:/usr/lib /usr/sbin/chroot "$root" /bin/sh "$1"; }
trace="$root/tmp/trace"
printf 'ETHER_MODE=yes\nETHER_KEEP_WIFI=no\n' > "$root/tmp/SD0/wifi.conf"
run /etc/init.d/S99postboot
[[ ! -e $trace && ! -e $root/proc/ambarella/usbphy0 ]]
echo 'PASS: S99postboot with wifi.conf alone does not start USB'
for test in normal module-failure; do
    : > "$trace"
    rm -f "$root/tmp/wifi.conf" "$root/proc/ambarella/usbphy0"
    if [[ $test == module-failure ]]; then touch "$root/tmp/module-failure"; fi
    run "/$scripts/wifi_start.sh" > "$root/output"
    grep -qx device "$root/proc/ambarella/usbphy0"
    grep -qx 'modprobe g_ether' "$trace"
    grep -qx 'ifconfig usb0 up' "$trace"
    grep -q '^dnsmasq -i usb0 ' "$trace"
    grep -qx 'SendToRTOS net_ready 192.168.100.1' "$trace"
    if grep -Eq 't_gpio|wlan0' "$trace"; then exit 1; fi
    if [[ $test == normal ]]; then
        grep -q 'Connect ip done' "$root/output"
        echo 'PASS: explicit wifi_start.sh selects USB and skips radio startup'
    else
        grep -q 'Connect ip fail' "$root/output"
        echo 'PASS: stock net_ready is still sent on simulated g_ether failure'
    fi
done
