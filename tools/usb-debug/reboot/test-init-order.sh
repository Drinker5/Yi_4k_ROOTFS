#!/bin/bash
# Run the stock Linux tail of rcS under ARM binfmt, without a camera or RPC peer.
set -euo pipefail
base=$(realpath "${1:?expected extracted v1.10.52 rootfs}")
[[ $base != / && -x $base/bin/busybox && -x $base/usr/bin/SendToRTOS ]]
if [[ ${2-} != private ]]; then
    exec unshare --mount --net --pid --fork --mount-proc --propagation private \
        bash "$0" "$base" private
fi
[[ $$ == 1 ]]
root=$(mktemp -d)
trap 'rm -rf -- "$root"' EXIT
mkdir -p "$root"/{bin,dev,lib,usr/bin,usr/lib,usr/local/share/script,etc/init.d,tmp/SD0}
: > "$root/dev/null"  # empty stdin for the background chip detector
cp -L "$base/bin/busybox" "$root/bin/"
cp -L "$base"/lib/{ld-linux-armhf.so.3,libc.so.6,libm.so.6,libpthread.so.0,libnsl.so.1,librt.so.1,libutil.so.1} "$root/lib/"
cp -L "$base/usr/lib/libtirpc.so.1" "$root/usr/lib/"
cp "$base/usr/bin/SendToRTOS" "$root/usr/bin/"
cp "$base"/etc/init.d/{rcS,S99bootdone,S99postboot} "$root/etc/init.d/"
for app in sh cp chmod dos2unix; do
    ln -s busybox "$root/bin/$app"
done
printf '#!/bin/sh\nexit 0\n' > "$root/usr/local/share/script/chip.detecting.sh"
chmod +x "$root/usr/local/share/script/chip.detecting.sh"

# Keep the actual SendToRTOS command parser. Substitute only its notifier library.
cat > "$root/mock.c" <<'C'
extern int puts(const char *);
extern char *getenv(const char *);
int AmbaEventNotify_Init(void) {
    if (*getenv("FAIL_INIT") == '0') return 0;
    puts("notify:unavailable");
    return -1;
}
int AmbaEventNotify_Send(unsigned event, void *data, unsigned size) {
    puts(event == 0x10000001 && !data && !size ? "notify:10000001" : "notify:unexpected");
    return 0;
}
void AmbaEventNotify_Release(void) {}
C
"${ZIG:-zig}" cc -target arm-linux-gnueabihf -nostdlib -shared -fPIC \
    "$root/mock.c" -o "$root/usr/lib/libambaeventnotifier.so"

check() {
    local trace
    trace=$(env -i PATH=/bin:/usr/bin QEMU_SET_ENV=LD_LIBRARY_PATH=/lib:/usr/lib \
        FAIL_INIT="$1" /usr/sbin/chroot "$root" /bin/sh /etc/init.d/rcS)
    printf '%s\n' "$trace"
    [[ $(grep -E '^(notify:|bootcmd:)' <<< "$trace") == "$2" ]]
}
check 0 'notify:10000001'
printf 'echo bootcmd:entered\r\n' > "$root/tmp/SD0/bootcmd.sh"
check 0 $'notify:10000001\nbootcmd:entered'
check 1 $'notify:unavailable\nbootcmd:entered'
echo 'PASS: rcS orders notifier before bootcmd; notifier failure does not block bootcmd'
